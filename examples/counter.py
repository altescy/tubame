from dataclasses import dataclass, replace
from typing import assert_never

from tubame import App, Button, Done, HStack, Inline, Text, Transition, View, none


@dataclass(frozen=True)
class Model:
    count: int = 0


@dataclass(frozen=True)
class Increment:
    pass


@dataclass(frozen=True)
class Accept:
    pass


type Msg = Increment | Accept


def view(model: Model) -> View[Msg]:
    return HStack(
        Text(f"Count: {model.count}"),
        Button("inc", "+", on_press=Increment()),
        Button("ok", "OK", on_press=Accept()),
        gap=1,
    )


def update(model: Model, msg: Msg) -> Transition[Model, Msg]:
    match msg:
        case Increment():
            return replace(model, count=model.count + 1), none()
        case Accept():
            return Done(model)
        case _:
            assert_never(msg)


app = App(initial=Model(), view=view, update=update)

if __name__ == "__main__":
    result = app.run(Inline(keep=False))
    print(f"Accepted: {result.count}")
