from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, PositiveInt, model_validator


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)


class Task(Schema):
    id: PositiveInt
    agent: Literal["research", "analysis", "coding"]
    task: str = Field(min_length=1, max_length=1000)
    depends_on: list[PositiveInt] = Field(default_factory=list)


class Plan(Schema):
    tasks: list[Task] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def validate_order(self):
        seen = set()
        for task in self.tasks:
            if task.id in seen:
                raise ValueError("Duplicate task ID")
            deps = set(task.depends_on)
            if not deps <= seen or len(deps) != len(task.depends_on):
                raise ValueError("Dependencies must be unique, previously listed task IDs")
            seen.add(task.id)
        return self


class Source(BaseModel):
    title: str
    url: HttpUrl
    content: str = Field(min_length=1)


class Result(Schema):
    task: Task
    output: str = Field(min_length=1)
    sources: list[Source] = Field(default_factory=list)


class Review(Schema):
    approved: bool
    feedback: str = Field(min_length=1)
    revise_ids: list[PositiveInt] = Field(description="Task IDs needing fixes, empty if approved")

    @model_validator(mode="after")
    def check_verdict(self):
        if self.approved == bool(self.revise_ids):
            raise ValueError("Only rejected reviews require revision targets")
        return self
