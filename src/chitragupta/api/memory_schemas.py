"""Request and response models for `/api/v1/memory` (Phase 3 M4, plan section 5 "M4").

The four settings are independent and default off. Entries expose only the owner's own memory text,
its kind, state, provenance (inferred by the model or edited by the user), age and how many learning
activities support it: never the supporting conversation text, prompts or provider output.
"""
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from .schemas import ItemId, Request, Response, Timestamp


class MemorySettingsUpdate(Request):
    extraction: bool = Field(description="Automatically propose memories after eligible tutor activity")
    storage: bool = Field(description="Keep proposed memories")
    use_in_context: bool = Field(description="Use memories when answering")
    disclosure: bool = Field(description="Allow memories and activity to be sent to the configured provider")


class MemorySettings(Response):
    extraction: bool
    storage: bool
    use_in_context: bool
    disclosure: bool
    version: int = Field(ge=0, description="Send as If-Match on the next update")
    generation: int = Field(ge=0, description="Advances on every clear")


class MemoryEntry(Response):
    id: ItemId
    key: str
    kind: Literal["interest", "preference", "recurring_goal"]
    state: Literal["inferred", "confirmed", "disabled"]
    text: str
    origin: Literal["inferred", "user"]
    version: int = Field(ge=1)
    stale: bool = Field(description="An inference without support for 90 days; never used in answers")
    updated_at: Timestamp
    support_count: int = Field(ge=0)


class MemoryList(Response):
    entries: list[MemoryEntry]
    inferred_limit: int = Field(description="At most this many active inferred memories are kept")


class MemoryUpdate(Request):
    action: Literal["confirm", "edit", "disable", "enable", "reject"]
    text: Annotated[str, StringConstraints(min_length=1, max_length=200)] | None = None


class MemoryUpdateResult(Response):
    entry: MemoryEntry | None = Field(description="None after reject: the memory is deleted and suppressed")


class MemoryClear(Request):
    confirmation: Annotated[str, StringConstraints(max_length=40)] = Field(
        description='Must be exactly "clear my memory"')
