from datetime import date, timedelta
import json
from primp import Client
from selectolax.lexbor import LexborHTMLParser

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


def parse_all_flights(html: str) -> list[Flights]:
    """Extract both 'Top flights' (payload[2][0]) and 'Other flights' (payload[3][0])."""
    parser = LexborHTMLParser(html)

    #find js
    script = parser.css_first(r"script.ds\:1")
    if script is None:
        return []

    # Data discovery by @kftang, huge shout out!
    data = script.text().split("data:", 1)[1].rsplit(",", 1)[0]
    payload = json.loads(data)

    top_flights = (payload[2][0] if len(payload) > 2 and payload[2] else None) or []
    other_flights = (payload[3][0] if len(payload) > 3 and payload[3] else None) or []

    results: list[Flights] = []
    for k in [*top_flights, *other_flights]:
        flight = k[0]
        price = k[1][0][1]
        if price is None:
            continue

        sg_flights = [
            SingleFlight(
                from_airport=Airport(code=leg[3], name=leg[4]),
                to_airport=Airport(code=leg[6], name=leg[5]),
                departure=SimpleDatetime(date=tuple(leg[20]), time=_parse_time(leg[8])),
                arrival=SimpleDatetime(date=tuple(leg[21]), time=_parse_time(leg[10])),
                duration=leg[11],
                plane_type=leg[17],
            )
            for leg in flight[2]
        ]

        extras = flight[22]
        results.append(
            Flights(
                type=flight[0],
                price=price,
                airlines=flight[1],
                flights=sg_flights,
                carbon=CarbonEmission(
                    typical_on_route=extras[8],
                    emission=extras[7],
                ),
            )
        )

    return results


def main() -> None:
    depart_date = (date.today() + timedelta(days=60)).isoformat()
    print(f"Searching one-way MAD -> LHR on {depart_date}...\n")

    query = create_query(
        flights=[FlightQuery(date=depart_date, from_airport="MAD", to_airport="LHR")],
        seat="economy",
        trip="one-way",
        passengers=Passengers(adults=1),
        currency="EUR",
    )

    client = Client(
        impersonate="chrome_145",
        impersonate_os="macos",
        referer=True,
        cookie_store=True,
    )
    res = client.get(
        URL,
        params=query.params(),
        cookies={
            "CONSENT": "PENDING+987",
            "SOCS": "CAESHAgBEhJnd3NfMjAyMzA4MTAtMF9SQzIaAmVuIAEaBgiAo_CmBg",
        },
    )
    parser = LexborHTMLParser(res.text)
    script = parser.css_first(r"script.ds\:1")
    print("Status:", res.status_code, "| Script found:", script is not None)
    if script is None:
        print("Title:", parser.css_first("title").text() if parser.css_first("title") else "No title")
    else:
        data = script.text().split("data:", 1)[1].rsplit(",", 1)[0]
        payload = json.loads(data)
        print("payload[2] type:", type(payload[2]), "len:", len(payload[2]) if isinstance(payload[2], list) else None)
        print("payload[3] type:", type(payload[3]), "len:", len(payload[3]) if isinstance(payload[3], list) else None)

    flights = parse_all_flights(res.text)
    print(f"Found {len(flights)} total flights (Top + Other):\n")

    for i, f in enumerate(flights[:6], start=1):
        leg = f.flights[0]
        print(f"{i}. €{f.price} | {f.airlines} | {leg.departure.time} -> {leg.arrival.time} | {leg.duration} min")


if __name__ == "__main__":
    main()