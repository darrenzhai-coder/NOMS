/** Login page (HM-AUTH-01): credential login, lockout hint, first-login rotation. */
import { router } from '@kit.ArkUI';
import { AuthStore } from '../state/AuthStore';
import { ApiError } from '../network/ApiError';
import { AppColor, AppSize } from '../common/Theme';
import { AppConfig } from '../common/AppConfig';
import { UserPayload } from '../common/types/Auth';
import { ComplianceNotice } from '../components/ComplianceNotice';

const MAX_ATTEMPTS: number = 5;

@Entry
@Component
struct LoginPage {
  @State username: string = '';
  @State password: string = '';
  @State newPassword: string = '';
  @State mustRotate: boolean = false;
  @State loading: boolean = false;
  @State errorText: string = '';
  @State failedAttempts: number = 0;

  async submit(): Promise<void> {
    if (this.username.trim().length === 0 || this.password.length === 0) {
      this.errorText = '请输入用户名与口令';
      return;
    }
    if (this.failedAttempts >= MAX_ATTEMPTS) {
      this.errorText = '连续失败已达 5 次，账号已锁定 15 分钟（由服务端判定）';
      return;
    }
    this.loading = true;
    this.errorText = '';
    try {
      const user: UserPayload = await AuthStore.login(this.username.trim(), this.password, this.newPassword);
      this.failedAttempts = 0;
      if (user.mustChangePassword) {
        this.mustRotate = true;
        this.errorText = '首次登录必须修改口令：请输入新口令后再次提交';
        return;
      }
      router.replaceUrl({ url: 'pages/MainPage' });
    } catch (err) {
      this.failedAttempts += 1;
      const error: ApiError = err as ApiError;
      if (error.code === 401) {
        this.errorText = '用户名或口令错误（失败次数由服务端统一计数）';
      } else if (error.code === 0) {
        this.errorText = '无法连接后端，请检查网络或 Mock 服务是否启动';
      } else {
        this.errorText = error.hint();
      }
    } finally {
      this.loading = false;
    }
  }

  build() {
    Column() {
      Scroll() {
        Column({ space: AppSize.GAP_LG }) {
          Column({ space: 6 }) {
            Text('NOM').fontSize(30).fontWeight(FontWeight.Bold).fontColor(AppColor.PRIMARY);
            Text('核电设备智能运维').fontSize(AppSize.FONT_BODY).fontColor(AppColor.TEXT_SECONDARY);
            Text('鸿蒙移动端').fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_TERTIARY);
          }
          .alignItems(HorizontalAlign.Start)
          .width('100%');

          Column({ space: AppSize.GAP_MD }) {
            TextInput({ placeholder: '用户名', text: this.username })
              .height(AppSize.TOUCH_MIN)
              .onChange((value: string) => {
                this.username = value;
              });
            TextInput({ placeholder: '口令', text: this.password })
              .type(InputType.Password)
              .height(AppSize.TOUCH_MIN)
              .onChange((value: string) => {
                this.password = value;
              });
            if (this.mustRotate) {
              TextInput({ placeholder: '新口令（不少于 8 位，含字母与数字）', text: this.newPassword })
                .type(InputType.Password)
                .height(AppSize.TOUCH_MIN)
                .onChange((value: string) => {
                  this.newPassword = value;
                });
            }
            if (this.errorText.length > 0) {
              Text(this.errorText)
                .fontSize(AppSize.FONT_SMALL)
                .fontColor(AppColor.DANGER)
                .width('100%');
            }
            Button(this.loading ? '登录中…' : '登录')
              .width('100%')
              .height(AppSize.TOUCH_MIN)
              .backgroundColor(AppColor.PRIMARY)
              .enabled(!this.loading)
              .onClick(() => {
                this.submit();
              });
          }
          .width('100%')
          .padding(AppSize.CARD_PADDING)
          .backgroundColor(AppColor.SURFACE)
          .borderRadius(AppSize.CARD_RADIUS)
          .shadow({ radius: AppSize.CARD_SHADOW_RADIUS, color: AppSize.CARD_SHADOW_COLOR, offsetY: AppSize.CARD_SHADOW_OFFSET_Y });

          Text(`Mock 模式：${AppConfig.MOCK_MODE ? '开启' : '关闭'}  ·  会话凭据由服务端 Cookie 下发`)
            .fontSize(AppSize.FONT_TINY)
            .fontColor(AppColor.TEXT_TERTIARY);

          ComplianceNotice({});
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