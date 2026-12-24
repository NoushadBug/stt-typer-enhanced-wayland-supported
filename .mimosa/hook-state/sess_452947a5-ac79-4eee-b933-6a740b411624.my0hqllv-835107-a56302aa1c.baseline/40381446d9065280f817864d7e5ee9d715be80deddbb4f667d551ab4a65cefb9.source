#!/usr/bin/env python3
"""Read one menu item out of a gdbus dump of a dbusmenu layout.

    gdbus call ... --method com.canonical.dbusmenu.GetLayout -- 0 -1 "@as []" \\
      | menu_item.py "Auto typing" toggle-state

Prints the value of that property (the text between < and >) for the item
with exactly that label, and its id for the property "id". Prints nothing
when there is no such item or property. The dump is parsed rather than
grepped: labels may contain regex metacharacters.
"""
import re
import sys

ITEM = re.compile(r"<\((\d+), \{([^{}]*)\}, @av ")


def main() -> int:
    want, prop = sys.argv[1], sys.argv[2]
    for item_id, props in ITEM.findall(sys.stdin.read()):
        label = re.search(r"'label': <'(.*?)'>", props)
        if label is None or label.group(1) != want:
            continue
        if prop == "id":
            print(item_id)
            return 0
        key = "'" + prop + "': <"
        at = props.find(key)
        if at < 0:
            return 1
        value = props[at + len(key) :]
        # <'text'> for strings, <0>, <false>, ... for everything else.
        print(value[1 : value.index("'>")] if value.startswith("'") else value[: value.index(">")])
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
