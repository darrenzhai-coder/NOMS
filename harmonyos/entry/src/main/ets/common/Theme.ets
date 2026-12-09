/**
 * UI design tokens (H0-07), aligned with the Web token palette so that status
 * semantics stay identical across endpoints.
 */
export class AppColor {
  static readonly PRIMARY: string = '#0A5C9E';
  static readonly PRIMARY_DARK: string = '#084B82';
  static readonly PRIMARY_LIGHT: string = '#E6F0F8';

  static readonly BACKGROUND: string = '#F4F6F9';
  static readonly SURFACE: string = '#FFFFFF';
  static readonly SURFACE_ALT: string = '#F8FAFC';

  static readonly TEXT_PRIMARY: string = '#1A1A1A';
  static readonly TEXT_SECONDARY: string = '#5B6570';
  static readonly TEXT_TERTIARY: string = '#8A939C';

  static readonly BORDER: string = '#DFE4EA';
  static readonly DIVIDER: string = '#EEF1F4';

  static readonly DANGER: string = '#DC2626';
  static readonly DANGER_DARK: string = '#991B1B';
  static readonly DANGER_BG: string = '#FEE2E2';
  static readonly WARNING: string = '#D97706';
  static readonly WARNING_BG: string = '#FEF3C7';
  static readonly SUCCESS: string = '#059669';
  static readonly SUCCESS_BG: string = '#D1FAE5';
  static readonly INFO: string = '#1E40AF';
  static readonly INFO_BG: string = '#DBEAFE';
  static readonly NEUTRAL: string = '#6B7280';
  static readonly NEUTRAL_BG: string = '#F3F4F6';

  /** Health levels (backend HealthLevel enum). */
  static readonly HEALTH_HEALTHY: string = '#059669';
  static readonly HEALTH_DEGRADED: string = '#D97706';
  static readonly HEALTH_AT_RISK: string = '#DC2626';
  static readonly HEALTH_CRITICAL: string = '#B91C1C';
  static readonly HEALTH_FAILED: string = '#991B1B';
  static readonly HEALTH_UNKNOWN: string = '#6B7280';

  /** Warning severities. */
  static readonly LEVEL_CRITICAL_FG: string = '#991B1B';
  static readonly LEVEL_CRITICAL_BG: string = '#FEE2E2';
  static readonly LEVEL_MAJOR_FG: string = '#9A3412';
  static readonly LEVEL_MAJOR_BG: string = '#FED7AA';
  static readonly LEVEL_MINOR_FG: string = '#854D0E';
  static readonly LEVEL_MINOR_BG: string = '#FEF9C3';
  static readonly LEVEL_INFO_FG: string = '#1E40AF';
  static readonly LEVEL_INFO_BG: string = '#DBEAFE';
}

export class AppSize {
  static readonly PAGE_PADDING: number = 16;
  static readonly CARD_RADIUS: number = 12;
  static readonly CARD_PADDING: number = 16;
  static readonly GAP_SM: number = 8;
  static readonly GAP_MD: number = 12;
  static readonly GAP_LG: number = 16;
  static readonly FONT_H1: number = 24;
  static readonly FONT_H2: number = 20;
  static readonly FONT_H3: number = 16;
  static readonly FONT_BODY: number = 14;
  static readonly FONT_SMALL: number = 12;
  static readonly FONT_TINY: number = 10;
  static readonly TOUCH_MIN: number = 44;
  static readonly TAB_BAR_HEIGHT: number = 56;
  static readonly HEADER_HEIGHT: number = 52;
  static readonly CARD_SHADOW_RADIUS: number = 8;
  static readonly CARD_SHADOW_COLOR: string = '#14000000';
  static readonly CARD_SHADOW_OFFSET_Y: number = 2;
  static readonly FLOAT_SHADOW_RADIUS: number = 12;
  static readonly FLOAT_SHADOW_COLOR: string = '#1A000000';
  static readonly FLOAT_SHADOW_OFFSET_Y: number = 4;
}