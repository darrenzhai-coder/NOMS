/** Change password (H1-03), also used as forced first-login rotation. */
import { router } from '@kit.ArkUI';
import { AuthStore } from '../state/AuthStore';
import { ApiError } from '../network/ApiError';
import { AppColor, AppSize } from '../common/Theme';
import { PasswordPolicy } from '../common/types/Auth';
import { PageHeader } from '../components/PageHeader';
import { RouteGuard } from '../security/RouteGuard';

interface PasswordParams {
  forced: boolean;
}

@Entry
@Component
struct ChangePasswordPage {
  @State oldPassword: string = '';
  @State newPassword: string = '';
  @State confirmPassword: string = '';
  @State message: string = '';
  @State success: boolean = false;
  @State forced: boolean = false;
  @State loading: boolean = false;

  aboutToAppear(): void {
    if (!RouteGuard.ensureAuthenticated()) {
      return;
    }
    const params = router.getParams() as PasswordParams;
    if (params !== undefined && params.forced === true) {
      this.forced = true;
    }
  }

  async submit(): Promise<void> {
    if (this.newPassword !== this.confirmPassword) {
      this.message = '两次输入的新口令不一致';
      return;
    }
    const policy: string = PasswordPolicy.validate(this.newPassword);
    if (policy.length > 0) {
      this.message = policy;
      return;
    }
    this.loading = true;
    try {
      await AuthStore.changePassword(this.oldPassword, this.newPassword);
      this.success = true;
      this.message = '口令已更新，正在返回…';
      setTimeout(() => {
        router.back();
      }, 800);
    } catch (err) {
      const error: ApiError = err as ApiError;
      this.message = error.hint();
    } finally {
      this.loading = false;
    }
  }

  build() {
    Column() {
      PageHeader({
        title: this.forced ? '首次登录修改口令' : '修改口令',
        showBack: !this.forced,
        onBack: () => {
          router.back();
        }
      });
      Scroll() {
        Column({ space: AppSize.GAP_MD }) {
          if (this.forced) {
            Text('出于安全要求（C-SEC-12），首次登录必须修改初始口令后才能进入系统。')
              .fontSize(AppSize.FONT_SMALL)
              .fontColor(AppColor.WARNING)
              .padding(AppSize.GAP_MD)
              .backgroundColor(AppColor.WARNING_BG)
              .borderRadius(8)
              .width('100%');
          }
          Column({ space: AppSize.GAP_MD }) {
            TextInput({ placeholder: '当前口令', text: this.oldPassword })
              .type(InputType.Password)
              .height(AppSize.TOUCH_MIN)
              .onChange((value: string) => {
                this.oldPassword = value;
              });
            TextInput({ placeholder: '新口令（≥8 位，含字母与数字）', text: this.newPassword })
              .type(InputType.Password)
              .height(AppSize.TOUCH_MIN)
              .onChange((value: string) => {
                this.newPassword = value;
              });
            TextInput({ placeholder: '再次输入新口令', text: this.confirmPassword })
              .type(InputType.Password)
              .height(AppSize.TOUCH_MIN)
              .onChange((value: string) => {
                this.confirmPassword = value;
              });
            if (this.message.length > 0) {
              Text(this.message)
                .fontSize(AppSize.FONT_SMALL)
                .fontColor(this.success ? AppColor.SUCCESS : AppColor.DANGER)
                .width('100%');
            }
            Button(this.loading ? '提交中…' : '提交')
              .width('100%')
              .height(AppSize.TOUCH_MIN)
              .backgroundColor(AppColor.PRIMARY)
              .enabled(!this.loading)
              .onClick(() => {
                this.submit();
              });
          }
          .padding(AppSize.CARD_PADDING)
          .backgroundColor(AppColor.SURFACE)
          .borderRadius(AppSize.CARD_RADIUS)
          .width('100%');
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