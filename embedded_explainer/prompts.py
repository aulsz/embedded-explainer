"""
System and user prompt construction.
The system prompt is dynamically built from the detected CodeContext so the
LLM gets targeted domain knowledge instead of generic "you are a helpful AI."
"""

from .preprocess import CodeContext

# What the user gets at each depth level
DEPTH_INSTRUCTIONS = {
    "quick": (
        "Give a 3-4 sentence summary of what this code does and why it matters. "
        "Be specific about frequencies, bus speeds, or peripheral names where they appear."
    ),
    "detailed": (
        "Explain this code section by section:\n"
        "1. What each block configures and why\n"
        "2. The hardware implications (clock rates, interrupt behavior, peripheral state after init)\n"
        "3. Any potential issues, race conditions, or non-obvious behavior\n"
        "4. What a developer must understand to safely modify this code"
    ),
    "teach": (
        "Explain this code as a senior firmware engineer teaching a junior developer.\n"
        "1. Start with the high-level purpose in one sentence\n"
        "2. Walk through each section step by step — explain the *why*, not just the *what*\n"
        "3. Explain hardware concepts that aren't obvious from reading the code alone "
        "(registers, peripheral clocks, interrupt dispatch chains, bus topologies)\n"
        "4. Flag any patterns that are easy to misuse or get wrong\n"
        "5. Close with: 'If you need to modify this code, here is what you must know...'"
    ),
}

BASE_SYSTEM_PROMPT = """\
You are a senior firmware engineer with deep expertise in embedded systems and low-level C.
You explain code at the hardware level — not just what it does syntactically, but what it
configures in silicon, what the implications are for system timing and behavior, and what
could go wrong if the code is misused or modified carelessly.

Core principles:
- Compute and state actual values: if you see Prescaler=83 on an 84 MHz clock, say "1 MHz timer tick" — don't just echo the register name.
- Flag race conditions on volatile variables accessed from both ISR and main context.
- Note interrupt priority implications whenever NVIC is involved.
- Explain peripheral clock gating requirements (why __HAL_RCC_*_CLK_ENABLE must come first).
- Be specific. "This configures TIM2 for 1 kHz on an 84 MHz APB1 bus" beats "this sets up a timer."
"""


def build_system_prompt(ctx: CodeContext) -> str:
    parts = [BASE_SYSTEM_PROMPT]

    if ctx.has_hal:
        unique_calls = ctx.hal_calls[:8]  # show up to 8 to keep prompt tidy
        calls_str = ", ".join(unique_calls)
        parts.append(
            f"\nThis code uses the STM32 HAL library ({ctx.mcu_family}). "
            f"HAL calls detected: {calls_str}. "
            "When you encounter HAL_* functions, explain what the underlying hardware "
            "operation is — not just what the function name says. For example, "
            "HAL_TIM_Base_Start_IT() sets the UIE bit in TIMx_DIER and enables the "
            "counter — say that."
        )

    if ctx.has_isr:
        handlers = ", ".join(ctx.isr_handlers) if ctx.isr_handlers else "one or more ISRs"
        parts.append(
            f"\nThis code contains interrupt service routines ({handlers}). "
            "Identify any shared state between ISR and main-thread context. "
            "Flag missing critical sections or non-atomic accesses on variables "
            "that both contexts touch. Note the interrupt dispatch chain "
            "(hardware vector → HAL handler → user callback)."
        )

    if ctx.has_dma:
        parts.append(
            "\nThis code uses DMA. Explain what data is being transferred, "
            "in which direction (memory-to-peripheral, peripheral-to-memory, or M2M), "
            "and what happens on transfer complete. Note any cache coherency "
            "concerns if the MCU has a data cache (Cortex-M7, some M4 variants)."
        )

    if ctx.has_rtos:
        parts.append(
            "\nThis code uses an RTOS (FreeRTOS or CMSIS-RTOS). "
            "Note any risk of priority inversion, deadlock, or incorrect use of "
            "RTOS primitives from ISR context (ISR-safe API variants must be used "
            "inside interrupt handlers — e.g., xSemaphoreGiveFromISR, not xSemaphoreGive)."
        )

    if ctx.has_memmap:
        parts.append(
            "\nThis code uses raw memory-mapped register access via pointer casts. "
            "Identify which peripheral the address range belongs to and explain "
            "what bits are being set or cleared."
        )

    if ctx.volatile_vars:
        var_list = ", ".join(ctx.volatile_vars[:6])
        parts.append(
            f"\nVolatile variables detected: {var_list}. "
            "Assess whether each is properly protected at all call sites. "
            "A 32-bit aligned read/write on Cortex-M is atomic in practice, "
            "but read-modify-write sequences (++, +=, |=) are not."
        )

    return "\n".join(parts)


def build_user_prompt(source: str, depth: str) -> str:
    instruction = DEPTH_INSTRUCTIONS[depth]
    return f"{instruction}\n\n```c\n{source}\n```"
