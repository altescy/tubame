from dataclasses import dataclass, replace
from typing import assert_never

from tubame.builtin.layout import HStack, VStack
from tubame.builtin.widgets import Badge, Button, ButtonVariant
from tubame.core import App, Done, Inline, KeyCode, Palette, Text, Transition, View, none


@dataclass(frozen=True)
class Model:
    count: int = 0


@dataclass(frozen=True)
class Change:
    amount: int


@dataclass(frozen=True)
class Accept:
    pass


type Msg = Change | Accept


def view(model: Model) -> View[Msg]:
    return (
        VStack(
            HStack(Badge("COUNTER"), Text(f"Count: {model.count}").bold(), gap=2),
            HStack(
                Button("inc", "Add 1", on_press=Change(1), variant=ButtonVariant.primary),
                Button("dec", "Subtract 1", on_press=Change(-1)),
                Button("ok", "Accept", on_press=Accept()),
                gap=2,
            ),
            Text("+ / - adjust   Tab move   Esc accept").foreground(Palette.muted),
            gap=1,
        )
        .bind("+", Change(1))
        .bind("-", Change(-1))
        .bind(KeyCode.ESCAPE, Accept())
    )


def update(model: Model, msg: Msg) -> Transition[Model, Msg]:
    match msg:
        case Change(amount):
            return replace(model, count=model.count + amount), none()
        case Accept():
            return Done(model)
        case _:
            assert_never(msg)


app = App(initial=Model(), view=view, update=update)


def main() -> None:
    result = app.run(Inline(keep=False))
    print(f"Accepted: {result.count}")


if __name__ == "__main__":
    main()
