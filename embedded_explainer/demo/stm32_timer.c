/**
 * stm32_timer.c
 * STM32F4 TIM2 — 1 kHz periodic interrupt
 *
 * Peripheral bus:  APB1 @ 42 MHz  →  timer clock x2 multiplier = 84 MHz
 * Counter clock:   84 MHz / (PSC+1) = 84 MHz / 84 = 1 MHz
 * Overflow rate:   1 MHz / (ARR+1)  = 1 MHz / 1000 = 1 kHz  (1 ms period)
 */

#include "stm32f4xx_hal.h"

TIM_HandleTypeDef htim2;
volatile uint32_t tick_count = 0;   /* incremented in ISR, read in main */

/* ── ISR dispatch chain ──────────────────────────────────────────────────── */

void TIM2_IRQHandler(void)
{
    HAL_TIM_IRQHandler(&htim2);     /* clears UIF flag in TIM2_SR, then
                                       dispatches HAL_TIM_PeriodElapsedCallback */
}

void HAL_TIM_PeriodElapsedCallback(TIM_HandleTypeDef *htim)
{
    if (htim->Instance == TIM2) {
        tick_count++;               /* 32-bit aligned write: atomic on Cortex-M4
                                       but read-modify-write — see notes below */
    }
}

/* ── Initialization ──────────────────────────────────────────────────────── */

HAL_StatusTypeDef Timer2_Init(void)
{
    /* 1. Gate the peripheral clock before touching any TIM2 register */
    __HAL_RCC_TIM2_CLK_ENABLE();

    htim2.Instance               = TIM2;
    htim2.Init.Prescaler         = 83;   /* 84 MHz / (83+1) = 1 MHz tick    */
    htim2.Init.CounterMode       = TIM_COUNTERMODE_UP;
    htim2.Init.Period            = 999;  /* 1 MHz / (999+1) = 1 kHz overflow */
    htim2.Init.ClockDivision     = TIM_CLOCKDIVISION_DIV1;
    htim2.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_ENABLE;

    if (HAL_TIM_Base_Init(&htim2) != HAL_OK) {
        return HAL_ERROR;
    }

    /* 2. Route TIM2 update interrupt through NVIC at the highest group priority */
    HAL_NVIC_SetPriority(TIM2_IRQn, 0, 0);
    HAL_NVIC_EnableIRQ(TIM2_IRQn);

    /* 3. Start counter and set UIE bit in TIM2_DIER to enable update-event IRQ */
    return HAL_TIM_Base_Start_IT(&htim2);
}
