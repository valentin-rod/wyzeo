import asyncio
from datetime import date, datetime, timezone

from wyzeo.provider import FastFlightsProvider, MockFlightProvider


def test_mock_provider_deterministic_output():
    mock = MockFlightProvider(base_price=500.0, currency="EUR")
    t = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)

    offers_a = asyncio.run(
        mock.search_offers(
            origin="mad",
            destination="nyc",
            depart_date=date(2027, 4, 10),
            return_date=date(2027, 4, 20),
            currency="eur",
            as_of=t,
        )
    )
    offers_b = asyncio.run(
        mock.search_offers(
            origin="mad",
            destination="nyc",
            depart_date=date(2027, 4, 10),
            return_date=date(2027, 4, 20),
            currency="eur",
            as_of=t,
        )
    )

    assert len(offers_a) == 1
    assert offers_a[0].price == offers_b[0].price
    assert offers_a[0].currency == "EUR"


def test_fast_flights_provider_uses_fallback_on_error(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("simulated network block")

    monkeypatch.setattr("wyzeo.provider.Client", boom)

    fallback = MockFlightProvider(base_price=420.0, currency="EUR")
    provider = FastFlightsProvider(timeout_seconds=2.0, fallback_provider=fallback)
    t = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)

    offers = asyncio.run(
        provider.search_offers(
            origin="MAD",
            destination="BCN",
            depart_date=date(2027, 3, 1),
            return_date=None,
            currency="EUR",
            as_of=t,
        )
    )

    assert len(offers) == 1
    assert offers[0].price > 0