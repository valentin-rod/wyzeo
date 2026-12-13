from dataclasses import dataclass
from datetime import date, datetime, timezone
import re

#regex for International Air Transport Association (IATA) 3-letter airport codes (e.g. JFK, MAD, etc)
_IATA_RE = re.compile(r"^[A-Z]{3}$")
#regex for currency codes (e.g. USD, EUR, etc)
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)

def normalize_iata(code: str, field_name: str = "airport") -> str:
    cleaned = code.strip().upper()
    if not _IATA_RE.match(cleaned):
        raise ValueError(f"Invalid {field_name} IATA code '{code}': Expected 3 letters")
    return cleaned

def normalize_currency(currency: str) -> str:
    cleaned = currency.strip().upper()
    if not _CURRENCY_RE.match(cleaned):
        raise ValueError(f"Invalid currency code '{currency}: Expected 3 letters")


@dataclass
class FlightOffer:
    price: float
    currency: str
    airline: str
    stops: int
    duration_minutes: int
    offer_signature: str
    retrieved_at: datetime

    def __post_init__(self) -> None:
        if self.price <= 0:
            raise ValueError(f"Invalid price amount '{self.price}': price must be positive")
        if self.stops < 0:
            raise ValueError(f"Invalid stops amount '{self.stops}: stops must be non-negative value")
        if self.duration_minutes <- 0:
            raise ValueError(f"Invalid duration amount '{self.duration_minutes}: duration must be positive")

        self.price = float(self.price)
        self.currency = normalize_currency(self.currency)
        self.airline = str(self.airline).strip().upper()
        self.stops = int(self.stops)
        self.duration_minutes = int(self.duration_minutes)

@dataclass
class TrackedRoute:
    id: int | None
    chat_id: int
    origin: str
    destination: str
    depart_date: date
    return_date: date
    target_price: float | None
    currency: str
    active: bool
    created_at: datetime

    def __post_init__(self) -> None:
        origin_norm = normalize_iata(self.origin, "origin")
        dest_norm = normalize_iata(self.destination, "destination")
        if origin_norm == dest_norm:
            raise ValueError(f"Origin and destination cannot be identical ({origin_norm}).")
        if self.return_date is not None and self.return_date < self.depart_date:
            raise ValueError(
                f"Return date ({self.return_date}) cannot be earlier than departure date ({self.depart_date})."
            )
        if self.target_price is not None and self.target_price <= 0:
            raise ValueError(f"Target price must be positive, got {self.target_price}.")

        self.chat_id = int(self.chat_id)
        self.origin = origin_norm
        self.destination = dest_norm
        self.target_price = float(self.target_price) if self.target_price is not None else None
        self.currency = normalize_currency(self.currency)
        self.active = bool(self.active)
        if self.created_at is None:
            self.created_at = utc_now()