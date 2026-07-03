"""
embedded-explainer CLI
Usage: embedded-explainer [FILE] [OPTIONS]
"""

import os
import sys
import json
from pathlib import Path
from typing import Optional

import click

DEMO_DIR = Path(__file__).parent / "demo"


def _print_tags(ctx) -> None:
    """Print detected pattern tags in dim text."""
    tags = []
    if ctx.has_hal:
        tags.append("STM32 HAL")
    if ctx.has_isr:
        count = f" ×{len(ctx.isr_handlers)}" if ctx.isr_handlers else ""
        tags.append(f"ISR{count}")
    if ctx.has_dma:
        tags.append("DMA")
    if ctx.has_timer:
        tags.append("Timer")
    if ctx.has_uart:
        tags.append("UART")
    if ctx.has_gpio:
        tags.append("GPIO")
    if ctx.has_spi:
        tags.append("SPI")
    if ctx.has_i2c:
        tags.append("I2C")
    if ctx.has_rtos:
        tags.append("RTOS")
    if ctx.has_memmap:
        tags.append("mem-mapped regs")
    if ctx.volatile_vars:
        tags.append(f"volatile ×{len(ctx.volatile_vars)}")
    if tags:
        click.echo(click.style("Detected: " + "  ·  ".join(tags), fg="bright_black"))


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.argument("file", type=click.Path(path_type=Path), required=False)
@click.option(
    "--depth", "-d",
    type=click.Choice(["quick", "detailed", "teach"]),
    default="detailed",
    show_default=True,
    help=(
        "quick  – 3-4 sentence summary\n"
        "detailed – section-by-section with hardware implications\n"
        "teach  – full walkthrough for a junior dev"
    ),
)
@click.option(
    "--stream/--no-stream",
    default=True,
    show_default=True,
    help="Stream tokens as they generate (default on).",
)
@click.option(
    "--demo",
    is_flag=True,
    help="Run on bundled STM32 TIM2 example — no API key required.",
)
@click.option(
    "--no-cache",
    is_flag=True,
    help="Skip cache lookup and force a fresh API call.",
)
@click.option(
    "--clear-cache",
    is_flag=True,
    help="Delete all cached responses and exit.",
)
@click.version_option(version="0.1.0", prog_name="embedded-explainer")
def main(
    file: Optional[Path],
    depth: str,
    stream: bool,
    demo: bool,
    no_cache: bool,
    clear_cache: bool,
) -> None:
    """Explain embedded C (and Python) code in plain English.

    Understands STM32 HAL, ISRs, DMA, timers, RTOS patterns, and
    memory-mapped peripherals — explaining *what the hardware is doing*,
    not just what the code says syntactically.

    \b
    Examples:
      embedded-explainer main.c
      embedded-explainer timer_config.c --depth teach
      embedded-explainer --demo
      embedded-explainer --demo --depth quick
    """
    from .preprocess import analyze_code
    from .prompts import build_system_prompt, build_user_prompt
    from .cache import compute_hash, get_cached, save_cache
    from .cache import clear_cache as _clear_cache

    # ── clear-cache shortcut ──────────────────────────────────────────────
    if clear_cache:
        n = _clear_cache()
        click.echo(click.style(f"Cleared {n} cached response(s).", fg="green"))
        return

    # ── demo mode (no API key needed) ─────────────────────────────────────
    if demo:
        demo_c = DEMO_DIR / "stm32_timer.c"
        demo_json = DEMO_DIR / "cached_response.json"

        source = demo_c.read_text(encoding="utf-8")
        responses = json.loads(demo_json.read_text(encoding="utf-8"))
        response_text = responses.get(depth, responses["detailed"])

        click.echo()
        click.echo(click.style("── embedded-explainer demo ──", fg="cyan", bold=True))
        click.echo(click.style(f"File: {demo_c.name}   Depth: {depth}", fg="bright_black"))
        click.echo()
        click.echo(click.style("Source:", fg="yellow", bold=True))
        click.echo(click.style(source, fg="bright_black"))
        click.echo()
        click.echo(click.style("Explanation:", fg="green", bold=True))
        click.echo(response_text)
        return

    # ── require a file if not demo ────────────────────────────────────────
    if file is None:
        raise click.UsageError(
            "Provide a FILE argument, or use --demo to run the built-in example."
        )

    if not file.exists():
        click.echo(click.style(f"Error: file not found: {file}", fg="red"), err=True)
        sys.exit(1)

    try:
        source = file.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        source = file.read_text(encoding="latin-1")

    if not source.strip():
        click.echo(click.style("Error: file is empty.", fg="red"), err=True)
        sys.exit(1)

    # ── analyze + build prompts ───────────────────────────────────────────
    ctx = analyze_code(source)
    system_prompt = build_system_prompt(ctx)
    user_prompt = build_user_prompt(source, depth)

    # ── cache lookup ──────────────────────────────────────────────────────
    file_hash = compute_hash(source, depth)
    if not no_cache:
        cached = get_cached(file_hash)
        if cached:
            click.echo()
            click.echo(click.style(
                f"── {file.name}  [{depth}]  (cached) ──", fg="cyan", bold=True
            ))
            _print_tags(ctx)
            click.echo()
            click.echo(cached)
            return

    # ── API key check ─────────────────────────────────────────────────────
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        click.echo(
            click.style(
                "\nError: ANTHROPIC_API_KEY is not set.\n"
                "  export ANTHROPIC_API_KEY=sk-ant-...\n\n"
                "No key? Try the built-in demo:\n"
                "  embedded-explainer --demo",
                fg="red",
            ),
            err=True,
        )
        sys.exit(1)

    try:
        import anthropic
    except ImportError:
        click.echo(
            click.style(
                "Error: 'anthropic' is not installed.\n"
                "  pip install anthropic",
                fg="red",
            ),
            err=True,
        )
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)

    # ── header ────────────────────────────────────────────────────────────
    click.echo()
    click.echo(click.style(f"── {file.name}  [{depth}] ──", fg="cyan", bold=True))
    _print_tags(ctx)
    click.echo()

    # ── call the API ──────────────────────────────────────────────────────
    full_response = ""
    model = os.environ.get("EXPLAINER_MODEL", "claude-3-5-haiku-20241022")

    try:
        if stream:
            with client.messages.stream(
                model=model,
                max_tokens=2048,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
            ) as s:
                for text in s.text_stream:
                    click.echo(text, nl=False)
                    full_response += text
            click.echo()  # final newline after stream
        else:
            response = client.messages.create(
                model=model,
                max_tokens=2048,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
            )
            full_response = response.content[0].text
            click.echo(full_response)

    except Exception as exc:  # noqa: BLE001
        click.echo(click.style(f"\nAPI error: {exc}", fg="red"), err=True)
        sys.exit(1)

    # ── cache the response ────────────────────────────────────────────────
    if not no_cache and full_response:
        save_cache(file_hash, full_response)


def cli() -> None:
    """Entry point for pyproject.toml [project.scripts]."""
    main()


if __name__ == "__main__":
    main()
