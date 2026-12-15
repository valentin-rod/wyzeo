import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
import re

from fast_flights import FlightQuery, Passengers, create_query
from fast_flights.fetcher import URL
from fast_flights.model import (
    Airport,
    CarbonEmission,
    Flights,
    SimpleDatetime,
    SingleFlight,
)
from fast_flights.parser import _parse_time
from primp import Client
from selectolax.lexbor import LexborHTMLParser

#from wyzeo import FlightSearchError
from wyzeo.models import FlightOffer, normalize_currency, normalize_iata, utc_now

_EU_CONSENT_COOKIES = {
    "CONSENT": "PENDING+987",
    "SOCS": "CAESHAgBEhJnd3NfMjAyMzA4MTAtMF9SQzIaAmVuIAEaBgiAo_CmBg",
}


def _parse_price(raw_price):
    if raw_price is None:
        return None
    if isinstance(raw_price, (int, float)):
        value = float(raw_price)
        return value if value > 0 else None

    cleaned = re.sub(r"[^0-9.]", "", str(raw_price))
    if not cleaned:
        return None
    try:
        value = float(cleaned)
    except ValueError:
        return None
    return value if value > 0 else None


def _extract_airline_code(flight_item):
    if flight_item.type and str(flight_item.type).strip():
        return str(flight_item.type).strip().upper()
    if flight_item.airlines and len(flight_item.airlines) > 0:
        first_airline = str(flight_item.airlines[0]).strip().upper()
        if first_airline:
            return first_airline
    return "UNK"


def _compute_duration_minutes(flight_item):
    if not flight_item.flights:
        return 60
    total = 0
    for leg in flight_item.flights:
        if leg.duration is not None:
            total += int(leg.duration)
    return total if total > 0 else 60


def _build_offer_signature(origin_code, dest_code, airline_code, stops, flight_item, trip_tag):
    dep_stamp = "00:00"
    if flight_item.flights and flight_item.flights[0].departure:
        dep_time = flight_item.flights[0].departure.time
        if dep_time:
            dep_stamp = str(dep_time).strip()
    return f"{origin_code}-{dest_code}-{airline_code}-{stops}-{dep_stamp}-{trip_tag}"


def _parse_all_flights_from_html(html):
    parser = LexborHTMLParser(html)
    script = parser.css_first(r"script.ds\:1")
    if script is None:
        return []

    script_text = script.text()
    if "data:" not in script_text:
        return []

    data = script_text.split("data:", 1)[1].rsplit(",", 1)[0]
    payload = json.loads(data)

    top_flights = (payload[2][0] if len(payload) > 2 and payload[2] else None) or []
    other_flights = (payload[3][0] if len(payload) > 3 and payload[3] else None) or []

    parsed = []
    for entry in [*top_flights, *other_flights]:
        if not entry or len(entry) < 2:
            continue
        flight = entry[0]
        price_block = entry[1]
        if not flight or not price_block or not price_block[0]:
            continue

        raw_price = price_block[0][1] if len(price_block[0]) > 1 else None
        price = _parse_price(raw_price)
        if price is None:
            continue

        legs_raw = flight[2] if len(flight) > 2 and flight[2] else []
        sg_flights = []
        for leg in legs_raw:
            dep_date = tuple(leg[20]) if len(leg) > 20 and leg[20] else (1970, 1, 1)
            arr_date = tuple(leg[21]) if len(leg) > 21 and leg[21] else (1970, 1, 1)
            dep_time = _parse_time(leg[8]) if len(leg) > 8 and leg[8] else ""
            arr_time = _parse_time(leg[10]) if len(leg) > 10 and leg[10] else ""
            leg_duration = int(leg[11]) if len(leg) > 11 and leg[11] is not None else 0
            plane_type = leg[17] if len(leg) > 17 else None

            sg_flights.append(
                SingleFlight(
                    from_airport=Airport(code=leg[3], name=leg[4]),
                    to_airport=Airport(code=leg[6], name=leg[5]),
                    departure=SimpleDatetime(date=dep_date, time=dep_time),
                    arrival=SimpleDatetime(date=arr_date, time=arr_time),
                    duration=leg_duration,
                    plane_type=plane_type,
                )
            )

        extras = flight[22] if len(flight) > 22 and flight[22] else []
        typical_emission = extras[8] if len(extras) > 8 else None
        emission = extras[7] if len(extras) > 7 else None

        parsed.append(
            Flights(
                type=flight[0] if len(flight) > 0 else None,
                price=price,
                airlines=flight[1] if len(flight) > 1 and flight[1] else [],
                flights=sg_flights,
                carbon=CarbonEmission(
                    typical_on_route=typical_emission,
                    emission=emission,
                ),
            )
        )

    return parsed


def _search_fast_flights_sync(
    origin_code,
    dest_code,
    depart_date,
    return_date,
    currency_code,
    retrieved_at,
):
    legs = [
        FlightQuery(
            date=depart_date.isoformat(),
            from_airport=origin_code,
            to_airport=dest_code,
        )
    ]
    trip_type = "one-way"
    trip_tag = "OW"
    if return_date is not None:
        trip_type = "round-trip"
        trip_tag = "RT"
        legs.append(
            FlightQuery(
                date=return_date.isoformat(),
                from_airport=dest_code,
                to_airport=origin_code,
            )
        )

    query = create_query(
        flights=legs,
        trip=trip_type,
        seat="economy",
        passengers=Passengers(adults=1, children=0, infants_in_seat=0, infants_on_lap=0),
        currency=currency_code,
    )

    client = Client(
        impersonate="chrome_145",
        impersonate_os="macos",
        referer=True,
        cookie_store=True,
    )
    response = client.get(
        URL,
        params=query.params(),
        cookies=_EU_CONSENT_COOKIES,
    )
    if response.status_code != 200:
        raise RuntimeError(f"Google Flights request returned HTTP {response.status_code}")

    parsed_flights = _parse_all_flights_from_html(response.text)
    offers = []
    for item in parsed_flights:
        price = _parse_price(item.price)
        if price is None:
            continue

        airline = _extract_airline_code(item)
        stops = max(0, len(item.flights) - 1)
        duration = _compute_duration_minutes(item)
        signature = _build_offer_signature(
            origin_code=origin_code,
            dest_code=dest_code,
            airline_code=airline,
            stops=stops,
            flight_item=item,
            trip_tag=trip_tag,
        )

        offers.append(
            FlightOffer(
                price=price,
                currency=currency_code,
                airline=airline,
                stops=stops,
                duration_minutes=duration,
                offer_signature=signature,
                retrieved_at=retrieved_at,
            )
        )

    offers.sort(key=lambda o: o.price)
    return offers


@dataclass
class FastFlightsProvider:
    timeout_seconds: float
    fallback_provider: object

    async def search_offers(
        self,
        origin,
        destination,
        depart_date,
        return_date,
        currency,
        as_of,
    ):
        origin_code = normalize_iata(origin, "origin")
        dest_code = normalize_iata(destination, "destination")
        currency_code = normalize_currency(currency)
        now = as_of if as_of is not None else utc_now()

        try:
            offers = await asyncio.wait_for(
                asyncio.to_thread(
                    _search_fast_flights_sync,
                    origin_code,
                    dest_code,
                    depart_date,
                    return_date,
                    currency_code,
                    now,
                ),
                timeout=self.timeout_seconds,
            )
            if offers:
                return offers
        except Exception:
            pass

        if self.fallback_provider is not None:
            return await self.fallback_provider.search_offers(
                origin=origin_code,
                destination=dest_code,
                depart_date=depart_date,
                return_date=return_date,
                currency=currency_code,
                as_of=now,
            )
        return []


@dataclass
class MockFlightProvider:
    base_price: float
    currency: str

    async def search_offers(
        self,
        origin,
        destination,
        depart_date,
        return_date,
        currency,
        as_of,
    ):
        origin_code = normalize_iata(origin, "origin")
        dest_code = normalize_iata(destination, "destination")
        currency_code = normalize_currency(currency if currency else self.currency)
        now = as_of if as_of is not None else datetime.now(timezone.utc)

        trip_tag = "RT" if return_date is not None else "OW"
        ret_str = return_date.isoformat() if return_date is not None else "NONE"
        seed = f"{origin_code}:{dest_code}:{depart_date.isoformat()}:{ret_str}:{trip_tag}"
        digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()
        offset = int(digest[:4], 16) % 75

        hour_index = now.timestamp() / 3600.0
        wave = math.sin(hour_index / 4.0) * 30.0
        dip = -90.0 if int(hour_index) % 6 == 0 else 0.0
        trip_factor = 1.0 if return_date is not None else 0.65

        price = round(max(85.0, (self.base_price + offset + wave + dip) * trip_factor), 2)
        stops = 0 if int(digest[4:6], 16) % 3 == 0 else 1
        duration = 450 if stops == 0 else 620
        airline = "IB" if origin_code.startswith("M") else "UX"
        signature = f"{origin_code}-{dest_code}-{airline}-{stops}-{trip_tag}"

        return [
            FlightOffer(
                price=price,
                currency=currency_code,
                airline=airline,
                stops=stops,
                duration_minutes=duration,
                offer_signature=signature,
                retrieved_at=now,
            )
        ]