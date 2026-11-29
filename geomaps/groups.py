"""Regions coloured by hand: a few named groups of counties (or of countries on a world map), each in a colour of its
own and listed in the legend by its name. For a worksheet's "colour the ASEAN countries", or the north, centre and
south of Taiwan. A county or country is in one group at most; those in none keep the land's plain colour.
"""
from __future__ import annotations

import re

from .engine import cmd, gp

GROUPS_MAX = 8
NAME_MAX = 30
COLOUR = re.compile(r"#[0-9a-fA-F]{6}")
LAYER = "group_"                                # the engine's layer of each group: group_0, group_1...
GREYS = [20, 65]                                # percentages of black the groups run between in black and white: the
                                                # lightest still shows against the white of the counties in none


class GroupError(ValueError):
    """The groups are not as they should be; the message is fit to show to the user."""


def normalize(value, known: list, shown: list, what: str) -> list:
    """The groups, checked: each {"name", "colour", "members"}. `known` are every name a member may have (a name
    outside them is refused), `shown` those on the map now (members outside them are let go, as when the map's area
    is made smaller). A member already in an earlier group is let go from a later one."""
    if not isinstance(value, list) or len(value) > GROUPS_MAX:
        raise GroupError(f"{what}：最多 {GROUPS_MAX} 組")
    out, taken = [], set()
    for index, group in enumerate(value, 1):
        if not isinstance(group, dict):
            raise GroupError(f"{what}第 {index} 組：格式不對")
        name, colour, members = group.get("name", ""), group.get("colour"), group.get("members", [])
        if not isinstance(name, str) or not isinstance(colour, str) or not COLOUR.fullmatch(colour):
            raise GroupError(f"{what}第 {index} 組：名稱要是文字，顏色寫成 #rrggbb")
        if not isinstance(members, list) or any(not isinstance(m, str) for m in members):
            raise GroupError(f"{what}第 {index} 組：成員格式不對")
        if len(members) > len(known):
            raise GroupError(f"{what}第 {index} 組：成員太多")
        unknown = [m for m in members if m not in known]
        if unknown:
            raise GroupError(f"{what}第 {index} 組：不認得「{'、'.join(unknown[:5])}」")
        kept = [m for m in shown if m in members and m not in taken]
        taken.update(kept)
        clean = "".join(c for c in name if c.isprintable()).strip()[:NAME_MAX]
        out.append({"name": clean, "colour": colour.lower(), "members": kept})
    return out


def shades(groups: list, grey: list | None) -> list:
    """Each group's colour as drawn: its own, or on a black-and-white map a grey, light to dark down the groups,
    between the percentages of black `grey` gives."""
    if grey is None:
        return [group["colour"] for group in groups]
    lightest, darkest = grey
    step = (darkest - lightest) / max(len(groups) - 1, 1)
    levels = [round(255 * (1 - (lightest + index * step) / 100)) for index in range(len(groups))]
    return [f"#{v:02x}{v:02x}{v:02x}" for v in levels]


def commands(groups: list, colours: list, source: str, field: str, sql_list, border: tuple = ("#00000000", 0)) -> tuple:
    """Commands that draw each group with members as a layer of `source` features whose `field` names a member,
    outlined as `border` (colour, width) says. Gives (the commands, the layers from the bottom up, the legend's rows)."""
    out, layers, rows = [], [], []
    for index, (group, colour) in enumerate(zip(groups, colours)):
        if not group["members"]:
            continue
        name = f"{LAYER}{index}"
        out += gp("exportFeatures", input=source, where=f"{field} IN ({sql_list(group['members'])})", output=name)
        out += cmd("layer.color", {"layer": name, "color": colour + "ff"})
        out += cmd("layer.outline", {"layer": name, "color": border[0], "width": border[1]})
        layers.append(name)
        rows.append(("swatch", colour, group["name"] or f"第 {index + 1} 組"))
    return out, layers, rows
