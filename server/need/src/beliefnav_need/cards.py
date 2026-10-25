"""Place cards: the structured description of a scene node that retrieval
embeds and the model scores (docs/07 §5.2)."""

from __future__ import annotations

from dataclasses import dataclass

from beliefnav_core.schemas import maps as m

# Scene node kinds a need can be sent to.
PLACE_KINDS = (m.SceneKind.ROOM, m.SceneKind.POI, m.SceneKind.OBJECT, m.SceneKind.AREA)


@dataclass(frozen=True)
class PlaceCard:
    id: str
    kind: str
    label: str
    floor: int
    nav_node: str
    aliases: tuple[str, ...]
    affordances: tuple[str, ...]
    services: tuple[str, ...]
    caption: str

    @classmethod
    def of(cls, node: m.SceneNode) -> PlaceCard:
        return cls(
            id=node.id,
            kind=node.kind.value,
            label=node.label,
            floor=node.floor,
            nav_node=node.nav_node,
            aliases=tuple(node.aliases),
            affordances=tuple(node.affordances),
            services=tuple(node.knowledge.services),
            caption=node.caption,
        )

    def text(self) -> str:
        """The text that retrieval embeds."""
        parts = [self.label, *self.aliases, *self.affordances, *self.services]
        if self.caption:
            parts.append(self.caption)
        return ". ".join(parts)

    def describe(self) -> str:
        """The description given to the model in the yes/no prompt."""
        lines = [f"{self.label} ({self.kind.lower()}, floor {self.floor})"]
        if self.aliases:
            lines.append("Also called: " + ", ".join(self.aliases))
        if self.affordances:
            lines.append("Offers: " + ", ".join(self.affordances))
        if self.services:
            lines.append("Services: " + ", ".join(self.services))
        if self.caption:
            lines.append(self.caption)
        return "\n".join(lines)


def cards(scene: m.SceneGraph) -> list[PlaceCard]:
    """Places a visitor can be sent to: staff-only and restricted rooms are
    left out (their door plates say so, ``knowledge.access``)."""
    return [
        PlaceCard.of(n)
        for n in scene.nodes
        if n.kind in PLACE_KINDS and n.knowledge.access == m.Access.PUBLIC
    ]
