"""lbd-hello's command. LBD calls it in the plugin's own process, with a `Context` (`ctx`) that
holds the plugin's settings."""

from lbd.plugins import log


def hello(ctx):
    """The command `hello`: a greeting to the name in the settings ("world" until it is changed)."""
    name = ctx.settings["name"]
    log.info("said hello to %s", name)          # a line in the plugin's log (Info)
    return f"Hello, {name}!"
