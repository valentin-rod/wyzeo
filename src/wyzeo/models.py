from dataclasses import dataclass
from datetime import date, datetime, timezone
import re

# regex for International Air Transport Association (IATA) 3-letter airport codes (e.g. JFK, MAD, etc)
_IATA_RE = re.compile(r"^[A-Z]{3}$")
# regex for currency codes (e.g. USD, EUR, etc)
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
        raise ValueError(f"Invalid currency code '{currency}': Expected 3 letters")
    return cleaned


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
        if self.duration_minutes <= 0:
            raise ValueError(f"Invalid duration amount '{self.duration_minutes}: duration must be positive")

        self.price = float(self.price)
        self.currency = normalize_currency(self.currency)
        self.airline = str(self.airline).strip().upper()
        self.stops = int(self.stops)
        self.duration_minutes = int(self.duration_minutes)

@dataclass
class TrackedRoute:
    id: int | None # unique database row number for flight route
    chat_id: int # unique int value assigned by Telegram to every user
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
            raise ValueError(f"Origin and destination airports cannot be the same: "
                             f"received origin '{origin_norm}' and destination '{dest_norm}'")
        if self.return_date is not None and self.return_date < self.depart_date:
            raise ValueError(f"Departure date cannot be before return date: "
                             f"received depart date '{self.depart_date} and return date {self.return_date}'")
        if self.target_price is not None and self.target_price <= 0:
            raise ValueError(f"Target price cannot be negative: receives target price '{self.target_price}{self.currency}'")

        self.chat_id = int(self.chat_id)
        self.origin = origin_norm
        self.destination = dest_norm
        self.target_price = float(self.target_price) if self.target_price is not None else None
        self.currency = normalize_currency(self.currency)
        self.active = bool(self.active)
        if self.created_at is None:
            self.created_at = utc_now()

    @property
    def trip_type(self) -> str:
        """'RT' for round-trip if return date is set, otherwise 'OW' for one-way"""
        trip_type = "OW"
        if self.return_date is not None:
            trip_type = "RT"
        return trip_type

    @property
    def route_key(self) -> str:
        """Unique route fingerprint formatted as 'ORIGIN-DEST:DEPART:RETURN:TYPE'"""
        ret_str = "NONE"
        if self.return_date is not None:
            ret_str = self.return_date.isoformat()
        route_key = f"{self.origin}-{self.destination}:{self.depart_date.isoformat()}:{ret_str}:{self.trip_type}"
        return route_key


@dataclass
class PriceObservation:
    id: int | None
    route_id: int
    observed_at: datetime
    price: float
    currency: str
    airline: str
    stops: int
    duration_minutes: int
    offer_signature: str

@dataclass
class AlertRecord:
    id: int | None
    route_id: int
    triggered_price: float
    sent_at: datetime