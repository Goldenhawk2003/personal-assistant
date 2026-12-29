import re

from Taurus.follow_up_resolver import Turn


TV_ACTIONS = frozenset({
    "turn_on_tv",
    "turn_off_tv",
    "mute_tv",
    "change_tv_volume",
})

FIRESTICK_ACTIONS = frozenset({
    "open_app",
    "firestick_navigation",
    "media_control",
})


def register_devices(
    session,
    host,
    *,
    tv=False,
    firestick=False,
):
    names = set()

    if tv:
        names.update(TV_ACTIONS)

    if firestick:
        names.update(FIRESTICK_ACTIONS)

    if not names:
        return

    def make(name, **fields):
        return host.action_adapter.validate_python(
            {"action": name, **fields}
        )

    def match(text, words):
        words = re.sub(
            r"^(?:(?:can|could|would) you )?(?:please )?",
            "",
            words,
        )

        words = words.rstrip(".!?").removesuffix(" please")
        words = words.replace("television", "tv")

        if tv:
            delta = session.memory.volume(words)

            if delta:
                return make(
                    "change_tv_volume",
                    direction=delta[0],
                    amount=delta[1],
                )
            power = re.fullmatch(
                r"(?:turn|switch|power) (?:the )?tv (on|off)",
                words,
            )

            if not power:
                power = re.fullmatch(
                    r"(?:turn|switch|power) (on|off) (?:the )?tv",
                    words,
                )

            if power:
                return make(f"turn_{power[1]}_tv")

            if words in {"mute tv", "mute the tv"}:
                return make("mute_tv")

            volume = re.fullmatch(
                r"turn (?:the )?"
                r"(?:tv(?: volume)?|volume) "
                r"(up|down)"
                r"(?: by ([0-9]{1,3}))?"
                r"(?: on (?:the )?tv)?",
                words,
            )

            if volume:
                return make(
                    "change_tv_volume",
                    direction=volume[1],
                    amount=int(volume[2] or 1),
                )

        if firestick:
            app = re.fullmatch(
                r"(?:launch|open) (netflix|prime video)",
                words,
            )

            if app:
                return make(
                    "open_app",
                    app_name=app[1],
                )

            navigation = re.fullmatch(
                r"(?:go |press )?"
                r"(up|down|left|right|home|back|select)"
                r" on the fire stick",
                words,
            )

            if navigation:
                return make(
                    "firestick_navigation",
                    direction=navigation[1],
                )

            if re.fullmatch(
                r"pause (?:the |my |this )?"
                r"(?:movie|film|show|video|playback|episode)",
                words,
            ):
                return make(
                    "media_control",
                    command="pause",
                )

            if words in {
                "next track",
                "previous track",
                "pause",
            }:
                return make(
                    "media_control",
                    command=words.split()[0],
                )

    def prepare(action):
        words = session.command_text

        if match(words, words) != action:
            return Turn(
                "rejected",
                "I couldn't verify that device command.",
                action.action,
            )

        return action, (), None

    def run(action):
        match action.action:

            case "turn_on_tv":
                host.turn_on_tv()

            case "turn_off_tv":
                host.turn_off_tv()

            case "mute_tv":
                host.mute_tv()

            case "change_tv_volume":
                change = (
                    host.turn_volume_up
                    if action.direction == "up"
                    else host.turn_volume_down
                )

                change(action.amount)

            case "open_app":
                host.open_app(action.app_name)

            case "firestick_navigation":
                host.navigate_firestick(action.direction)

            case "media_control":
                if action.command == "pause":
                    host.firestick.connect()
                    host.firestick.pause()
                else:
                    host.control_media(action.command)

        return "Command sent."

    session.register_handler(
        names,
        run,
        match=match,
        prepare=prepare,
        kind="device",
    )