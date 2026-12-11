"""The event poster contract shared by extraction, export and the backend."""

from datetime import date
import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints, TypeAdapter, model_validator


def valid_date(value: str) -> str:
    # Preserve printed partial dates when no year is visible; never supply a year.
    if re.match(r"^[0-9]{4}-[0-9]{1,2}-[0-9]{1,2}$", value):
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError("Vollständige Datumsangaben müssen YYYY-MM-DD verwenden")
        date.fromisoformat(value)
    return value


Text = Annotated[str, StringConstraints(max_length=2000)]
DateText = Annotated[Text, AfterValidator(valid_date)]
TimeText = Annotated[str, StringConstraints(pattern=r"^$|^([01][0-9]|2[0-3]):[0-5][0-9]$")]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class EventDate(StrictModel):
    start: DateText
    end: DateText
    doorsOpen: TimeText

    @model_validator(mode="after")
    def consistent_range(self):
        if all(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) for value in (self.start, self.end)):
            if self.end < self.start:
                raise ValueError("Veranstaltungsende liegt vor dem Beginn")
        return self


class Location(StrictModel):
    venue: Text
    city: Text
    country: Text


class Event(StrictModel):
    date: EventDate
    location: Location


class Artist(StrictModel):
    name: Text
    genre: Text


class Tickets(StrictModel):
    price: Text
    currency: Text
    presale: bool
    url: Text


class Organizer(StrictModel):
    name: Text
    website: Text


class Socials(StrictModel):
    instagram: Text
    facebook: Text
    tiktok: Text


class EventAnalysis(StrictModel):
    name: Text
    type: Literal["FESTIVAL", "CONCERT", "TOUR", "OTHER"]
    events: list[Event]
    artists: list[Artist]
    tickets: Tickets
    organizer: Organizer
    ageRestriction: Text
    description: Text
    website: Text
    socials: Socials
    extraInfo: list[Text]


class ForwardResult(StrictModel):
    status: Literal["forwarded"] = "forwarded"
    backend_status: int


AnalysisPayload = EventAnalysis
ANALYSIS_ADAPTER = TypeAdapter(AnalysisPayload)
