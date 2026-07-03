"""
Detect embedded C patterns so we can inject domain context into the prompt.
The goal: give the LLM what it needs to explain *hardware implications*,
not just what the function names say.
"""

import re
from dataclasses import dataclass, field
from typing import List


@dataclass
class CodeContext:
    has_hal: bool = False
    has_isr: bool = False
    has_dma: bool = False
    has_timer: bool = False
    has_uart: bool = False
    has_gpio: bool = False
    has_spi: bool = False
    has_i2c: bool = False
    has_rtos: bool = False
    has_memmap: bool = False          # raw memory-mapped register access
    volatile_vars: List[str] = field(default_factory=list)
    hal_calls: List[str] = field(default_factory=list)
    isr_handlers: List[str] = field(default_factory=list)
    mcu_family: str = "STM32"


def analyze_code(source: str) -> CodeContext:
    ctx = CodeContext()

    # --- STM32 HAL ---
    hal_matches = re.findall(r'\bHAL_\w+', source)
    if hal_matches:
        ctx.has_hal = True
        ctx.hal_calls = list(dict.fromkeys(hal_matches))  # unique, order-preserved

    # --- ISRs (both HAL naming convention and GCC attribute) ---
    isr_matches = re.findall(r'\b(\w+_IRQHandler)\s*\(', source)
    if isr_matches or re.search(r'__attribute__\s*\(\s*\(\s*interrupt', source):
        ctx.has_isr = True
        ctx.isr_handlers = list(dict.fromkeys(isr_matches))

    # --- DMA ---
    if re.search(r'\bDMA_|\bHAL_DMA_|\bLL_DMA_', source):
        ctx.has_dma = True

    # --- Timers ---
    if re.search(r'\bTIM_|\bHAL_TIM_|\bLL_TIM_', source):
        ctx.has_timer = True

    # --- UART / USART ---
    if re.search(r'\bUART_|\bUSART_|\bHAL_UART_|\bHAL_USART_', source):
        ctx.has_uart = True

    # --- GPIO ---
    if re.search(r'\bGPIO_|\bHAL_GPIO_|\bLL_GPIO_', source):
        ctx.has_gpio = True

    # --- SPI ---
    if re.search(r'\bSPI_|\bHAL_SPI_|\bLL_SPI_', source):
        ctx.has_spi = True

    # --- I2C ---
    if re.search(r'\bI2C_|\bHAL_I2C_|\bLL_I2C_', source):
        ctx.has_i2c = True

    # --- RTOS (FreeRTOS + CMSIS-RTOS patterns) ---
    if re.search(
        r'\bxTask|\bvTask|\bxQueue|\bxSemaphore|\bosDelay|\bosThread'
        r'|\bportENTER_CRITICAL|\bvPortYield|\bpvPortMalloc',
        source
    ):
        ctx.has_rtos = True

    # --- Raw memory-mapped register access ---
    if re.search(r'\*\s*\(\s*(uint|int|__IO)\d+_t\s*\*\s*\)\s*0x[0-9A-Fa-f]+', source):
        ctx.has_memmap = True

    # --- Volatile variables (shared state risk) ---
    ctx.volatile_vars = re.findall(r'\bvolatile\s+\w+\s+(\w+)', source)

    # --- MCU family hint from includes ---
    if re.search(r'stm32f[47]', source, re.IGNORECASE):
        ctx.mcu_family = "STM32F4/F7 (Cortex-M4/M7, up to 216 MHz)"
    elif re.search(r'stm32h7', source, re.IGNORECASE):
        ctx.mcu_family = "STM32H7 (Cortex-M7, up to 480 MHz, dual-core)"
    elif re.search(r'stm32l[045]', source, re.IGNORECASE):
        ctx.mcu_family = "STM32L0/L4/L5 (low-power Cortex-M0+/M4)"
    elif re.search(r'stm32g[04]', source, re.IGNORECASE):
        ctx.mcu_family = "STM32G0/G4 (Cortex-M0+/M4)"
    elif re.search(r'stm32wb', source, re.IGNORECASE):
        ctx.mcu_family = "STM32WB (dual-core: Cortex-M4 + M0+ for BLE)"

    return ctx
