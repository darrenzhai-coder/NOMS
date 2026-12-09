/** About: version, compliance statement, data classification and permissions. */
import { router } from '@kit.ArkUI';
import { AppColor, AppSize } from '../common/Theme';
import { AppConfig } from '../common/AppConfig';
import { ComplianceNotice } from '../components/ComplianceNotice';
import { PageHeader } from '../components/PageHeader';

@Entry
@Component
struct AboutPage {
  @Builder
  sectionTitle(text: string) {
    Text(text).fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium).width('100%');
  }

  @Builder
  bullet(text: string) {
    Row({ space: 6 }) {
      Text('·').fontSize(AppSize.FONT_SMALL).fontColor(AppColor.PRIMARY);
      Text(text).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_SECONDARY).layoutWeight(1);
    }
    .width('100%');
  }

  build() {
    Column() {
      PageHeader({
        title: '关于',
        showBack: true,
        onBack: () => {
          router.back();
        }
      });
      Scroll() {
        Column({ space: AppSize.GAP_MD }) {
          Column({ space: 6 }) {
            Text('NOM 核电设备智能运维').fontSize(AppSize.FONT_H2).fontWeight(FontWeight.Bold);
            Text(`鸿蒙移动端 v${AppConfig.APP_VERSION} · API 22`).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_SECONDARY);
            Text('华为云 CodeArts 构建产物').fontSize(AppSize.FONT_TINY).fontColor(AppColor.TEXT_TERTIARY);
          }
          .width('100%')
          .padding(AppSize.CARD_PADDING)
          .backgroundColor(AppColor.SURFACE)
          .borderRadius(AppSize.CARD_RADIUS)
          .alignItems(HorizontalAlign.Start);

          ComplianceNotice({});

          Column({ space: AppSize.GAP_SM }) {
            this.sectionTitle('数据分级（移动端）');
            this.bullet('L1 公开：系统名称、版本号、合规声明——可明文展示');
            this.bullet('L2 内部：设备列表、预警级别统计——可展示，缓存加密');
            this.bullet('L3 敏感：运行参数、诊断结论、预警详情——须认证，缓存加密，推送脱敏');
            this.bullet('L4 机密：安全级设备状态与保护系统参数——移动端不展示、不缓存');
          }
          .width('100%')
          .padding(AppSize.CARD_PADDING)
          .backgroundColor(AppColor.SURFACE)
          .borderRadius(AppSize.CARD_RADIUS)
          .alignItems(HorizontalAlign.Start);

          Column({ space: AppSize.GAP_SM }) {
            this.sectionTitle('权限最小化（SEC-HM-08）');
            this.bullet('相机：仅用于扫码录入设备编码');
            this.bullet('网络：仅访问配置的 NOM 后端');
            this.bullet('通知：仅推送预警等级与数量，不含设备名与故障详情');
            this.bullet('振动：仅在本地通知提醒时使用');
            this.bullet('麦克风：仅在语音查询时按需申请');
          }
          .width('100%')
          .padding(AppSize.CARD_PADDING)
          .backgroundColor(AppColor.SURFACE)
          .borderRadius(AppSize.CARD_RADIUS)
          .alignItems(HorizontalAlign.Start);

          Column({ space: 4 }) {
            Text('免责声明').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
            Text('本系统不提供任何生产控制指令入口（SEC-HM-13）。所有处置建议须由授权运行人员依据正式规程确认后执行。')
              .fontSize(AppSize.FONT_SMALL)
              .fontColor(AppColor.TEXT_SECONDARY);
          }
          .width('100%')
          .padding(AppSize.CARD_PADDING)
          .backgroundColor(AppColor.SURFACE)
          .borderRadius(AppSize.CARD_RADIUS)
          .alignItems(HorizontalAlign.Start);
        }
        .padding(AppSize.PAGE_PADDING)
        .width('100%');
      }
      .layoutWeight(1);
    }
    .width('100%')
    .height('100%')
    .backgroundColor(AppColor.BACKGROUND);
  }
}