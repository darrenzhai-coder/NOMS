/**
 * Status badge with triple redundancy (shape + color + text), mirroring the
 * Web state palette: fault=filled diamond, risk=hollow diamond,
 * unknown=dashed box + original value in aria label.
 */
import { AppColor, AppSize } from '../common/Theme';

export class BadgeSpec {
  shape: string = '';
  color: string = '';
  background: string = '';
  text: string = '';

  constructor(shape: string, color: string, background: string, text: string) {
    this.shape = shape;
    this.color = color;
    this.background = background;
    this.text = text;
  }
}

export class BadgeMapper {
  static forConclusion(status: string, variant: string): BadgeSpec {
    if (variant === 'fault') {
      return new BadgeSpec('◆', '#991B1B', '#FEE2E2', '明确判定：故障');
    }
    if (status === 'confirmed') {
      return new BadgeSpec('●', '#065F46', '#D1FAE5', '明确判定');
    }
    if (status === 'uncertain') {
      return new BadgeSpec('▲', '#9A3412', '#FED7AA', '不确定');
    }
    if (status === 'insufficient') {
      return new BadgeSpec('▢', AppColor.NEUTRAL, AppColor.NEUTRAL_BG, '数据不足');
    }
    return new BadgeSpec('▢', AppColor.NEUTRAL, AppColor.NEUTRAL_BG, '未登记状态');
  }

  static forHealth(score: number, level: string): BadgeSpec {
    if (score < 60) {
      return new BadgeSpec('◇', AppColor.DANGER, AppColor.DANGER_BG, '风险');
    }
    if (level === 'HEALTHY') {
      return new BadgeSpec('●', '#065F46', AppColor.SUCCESS_BG, '健康');
    }
    if (level === 'DEGRADED') {
      return new BadgeSpec('▲', '#9A3412', AppColor.WARNING_BG, '退化');
    }
    if (level === 'AT_RISK' || level === 'CRITICAL' || level === 'FAILED') {
      return new BadgeSpec('◆', AppColor.DANGER_DARK, AppColor.DANGER_BG, level);
    }
    return new BadgeSpec('▢', AppColor.NEUTRAL, AppColor.NEUTRAL_BG, '未登记状态');
  }

  static forWarningLevel(level: string): BadgeSpec {
    if (level === 'critical') {
      return new BadgeSpec('◆', AppColor.LEVEL_CRITICAL_FG, AppColor.LEVEL_CRITICAL_BG, '严重');
    }
    if (level === 'major') {
      return new BadgeSpec('▲', AppColor.LEVEL_MAJOR_FG, AppColor.LEVEL_MAJOR_BG, '重要');
    }
    if (level === 'minor') {
      return new BadgeSpec('▲', AppColor.LEVEL_MINOR_FG, AppColor.LEVEL_MINOR_BG, '一般');
    }
    if (level === 'info') {
      return new BadgeSpec('■', AppColor.LEVEL_INFO_FG, AppColor.LEVEL_INFO_BG, '提示');
    }
    return new BadgeSpec('▢', AppColor.NEUTRAL, AppColor.NEUTRAL_BG, '未登记等级');
  }
}

@Component
export struct StatusBadge {
  @Prop shape: string = '●';
  @Prop text: string = '';
  @Prop textColor: string = '#065F46';
  @Prop badgeColor: string = '#D1FAE5';
  @Prop rawValue: string = '';

  build() {
    Row({ space: 4 }) {
      Text(this.shape).fontSize(AppSize.FONT_SMALL).fontColor(this.textColor);
      Text(this.text).fontSize(AppSize.FONT_SMALL).fontColor(this.textColor);
    }
    .padding({ left: 8, right: 8, top: 3, bottom: 3 })
    .backgroundColor(this.badgeColor)
    .borderRadius(10)
    .border({ width: this.rawValue.length > 0 ? 1 : 0, color: AppColor.BORDER, style: BorderStyle.Dashed })
  }
}