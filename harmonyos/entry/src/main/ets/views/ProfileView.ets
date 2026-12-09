/** Profile tab: identity, feature entries, compliance notice, logout. */
import { router } from '@kit.ArkUI';
import { AuthStore } from '../state/AuthStore';
import { AppColor, AppSize } from '../common/Theme';
import { AppConfig } from '../common/AppConfig';
import { ComplianceNotice } from '../components/ComplianceNotice';

@Component
export struct ProfileView {
  @State showLogoutConfirm: boolean = false;

  private roleLabel(): string {
    const role: string = AuthStore.role();
    if (role === 'admin') {
      return '管理员';
    }
    if (role === 'operator') {
      return '运维员';
    }
    if (role === 'viewer') {
      return '查看者';
    }
    return '未登记角色';
  }

  @Builder
  menuItem(label: string, route: string, enabled: boolean, hint: string) {
    Row({ space: AppSize.GAP_SM }) {
      Column({ space: 2 }) {
        Text(label).fontSize(AppSize.FONT_BODY).fontColor(enabled ? AppColor.TEXT_PRIMARY : AppColor.TEXT_TERTIARY);
        if (hint.length > 0) {
          Text(hint).fontSize(AppSize.FONT_TINY).fontColor(AppColor.TEXT_TERTIARY);
        }
      }
      .layoutWeight(1)
      .alignItems(HorizontalAlign.Start);
      Text(enabled ? '›' : '—').fontSize(18).fontColor(AppColor.TEXT_TERTIARY);
    }
    .width('100%')
    .padding({ top: 12, bottom: 12 })
    .border({ width: { bottom: 1 }, color: AppColor.DIVIDER })
    .onClick(() => {
      if (enabled) {
        router.pushUrl({ url: route });
      }
    });
  }

  build() {
    Scroll() {
      Column({ space: AppSize.GAP_MD }) {
        Row({ space: AppSize.GAP_MD }) {
          Text(AuthStore.username().length > 0 ? AuthStore.username().substring(0, 1).toUpperCase() : 'N')
            .width(52)
            .height(52)
            .borderRadius(26)
            .backgroundColor(AppColor.PRIMARY)
            .fontColor(AppColor.SURFACE)
            .fontSize(22)
            .textAlign(TextAlign.Center);
          Column({ space: 2 }) {
            Text(AuthStore.username()).fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Bold);
            Text(`${this.roleLabel()} · ${AppConfig.APP_VERSION}`)
              .fontSize(AppSize.FONT_SMALL)
              .fontColor(AppColor.TEXT_SECONDARY);
          }
          .alignItems(HorizontalAlign.Start);
        }
        .width('100%')
        .padding(AppSize.CARD_PADDING)
        .backgroundColor(AppColor.SURFACE)
        .borderRadius(AppSize.CARD_RADIUS);

        Column() {
          this.menuItem('健康评分速查', 'pages/HealthListPage', true, '按健康分升序查看全厂设备');
          this.menuItem('速查入口（原子化形态）', 'pages/AtomicEntryPage', true, '预警/设备/健康三合一轻量视图');
          this.menuItem('诊断历史', 'pages/DiagnosisListPage', true, '查看历史诊断结论与判据');
          this.menuItem('运维知识库', 'pages/KbPage', true, '规程 / 手册 / 案例检索（离线可查）');
          this.menuItem('运维助手问答', 'pages/ChatPage', true, '仅表述层，不参与判定');
          this.menuItem('运维报告', 'pages/ReportsPage', true, '在线查看，不在移动端生成或导出');
          this.menuItem('系统自检', 'pages/SelfCheckPage', AuthStore.isAdmin(), '管理员可见完整自检');
          this.menuItem('平台设置（只读）', 'pages/SettingsPage', AuthStore.isAdmin(), '阈值与保留期由后端配置驱动');
          this.menuItem('审计日志', 'pages/AuditPage', AuthStore.isAdmin(), '操作留痕与追溯（管理员）');
          this.menuItem('联调环境', 'pages/DevSettingsPage', AuthStore.isAdmin(), '切换 Mock / 真实后端（仅测试）');
          this.menuItem('修改口令', 'pages/ChangePasswordPage', true, '');
          this.menuItem('关于与合规声明', 'pages/AboutPage', true, '');
        }
        .padding({ left: AppSize.CARD_PADDING, right: AppSize.CARD_PADDING })
        .backgroundColor(AppColor.SURFACE)
        .borderRadius(AppSize.CARD_RADIUS);

        ComplianceNotice({});

        Button('退出登录')
          .width('100%')
          .height(AppSize.TOUCH_MIN)
          .backgroundColor(AppColor.DANGER_BG)
          .fontColor(AppColor.DANGER)
          .onClick(() => {
            this.showLogoutConfirm = true;
          });

        if (this.showLogoutConfirm) {
          Column({ space: AppSize.GAP_SM }) {
            Text('退出后本地缓存将被清除（SEC-HM-18），确认退出？')
              .fontSize(AppSize.FONT_SMALL)
              .fontColor(AppColor.TEXT_SECONDARY);
            Row({ space: AppSize.GAP_SM }) {
              Button('取消')
                .layoutWeight(1)
                .height(38)
                .backgroundColor(AppColor.SURFACE_ALT)
                .fontColor(AppColor.TEXT_SECONDARY)
                .onClick(() => {
                  this.showLogoutConfirm = false;
                });
              Button('确认退出')
                .layoutWeight(1)
                .height(38)
                .backgroundColor(AppColor.DANGER)
                .onClick(() => {
                  AuthStore.logout();
                  router.replaceUrl({ url: 'pages/LoginPage' });
                });
            }
            .width('100%');
          }
          .padding(AppSize.CARD_PADDING)
          .backgroundColor(AppColor.SURFACE)
          .borderRadius(AppSize.CARD_RADIUS);
        }
      }
      .padding(AppSize.PAGE_PADDING)
      .width('100%');
    }
    .width('100%')
    .height('100%')
    .backgroundColor(AppColor.BACKGROUND);
  }
}