/**
 * 联调环境切换（仅管理员，仅测试用途）。
 * 保存的配置在下一次启动生效（启动引导读取后才建立连接），
 * 「测试连接」直接请求候选基地址的 /api/health，不带登录态。
 */
import { router } from '@kit.ArkUI';
import { http } from '@kit.NetworkKit';
import { BusinessError } from '@kit.BasicServicesKit';
import { AuthStore } from '../state/AuthStore';
import { DevConfigStore } from '../storage/DevConfigStore';
import { ApiPaths } from '../common/ApiPaths';
import { AppConfig } from '../common/AppConfig';
import { AppColor, AppSize } from '../common/Theme';
import { ViewState } from '../common/types/Common';
import { PageHeader } from '../components/PageHeader';
import { StateView } from '../components/StateView';

const CONNECT_TIMEOUT_MS: number = 5000;
const READ_TIMEOUT_MS: number = 5000;
const FORBIDDEN_TEXT: string = '仅管理员可改联调环境';
const KIND_OK: string = 'ok';
const KIND_ERROR: string = 'error';
const KIND_INFO: string = 'info';

@Entry
@Component
struct DevSettingsPage {
  @State mockMode: boolean = false;
  @State baseUrlInput: string = '';
  @State effectiveUrl: string = '';
  @State message: string = '';
  @State messageKind: string = KIND_INFO;
  @State forbidden: boolean = false;
  @State saving: boolean = false;
  @State testing: boolean = false;

  aboutToAppear(): void {
    if (!AuthStore.isAdmin()) {
      this.forbidden = true;
      return;
    }
    this.mockMode = DevConfigStore.currentMockMode();
    this.baseUrlInput = DevConfigStore.currentBaseUrl();
    this.effectiveUrl = AppConfig.baseUrl();
  }

  private setMessage(text: string, kind: string): void {
    this.message = text;
    this.messageKind = kind;
  }

  private messageColor(): string {
    if (this.messageKind === KIND_OK) {
      return AppColor.SUCCESS;
    }
    if (this.messageKind === KIND_ERROR) {
      return AppColor.DANGER;
    }
    return AppColor.TEXT_SECONDARY;
  }

  /** 去掉空白与结尾斜杠，避免拼接出双斜杠路径。 */
  private normalizedUrl(raw: string): string {
    let value: string = raw.trim();
    while (value.endsWith('/')) {
      value = value.substring(0, value.length - 1);
    }
    return value;
  }

  private isValidUrl(value: string): boolean {
    const lower: string = value.toLowerCase();
    if (lower.length === 0) {
      return false;
    }
    if (!lower.startsWith('http://') && !lower.startsWith('https://')) {
      return false;
    }
    const host: string = value.substring(value.indexOf('//') + 2);
    return host.length > 0;
  }

  async save(): Promise<void> {
    if (this.saving) {
      return;
    }
    const url: string = this.normalizedUrl(this.baseUrlInput);
    if (!this.isValidUrl(url)) {
      this.setMessage('后端基地址需以 http:// 或 https:// 开头，例如 http://192.168.1.10:8443', KIND_ERROR);
      return;
    }
    this.saving = true;
    try {
      await DevConfigStore.save(this.mockMode, url);
      this.baseUrlInput = url;
      this.effectiveUrl = AppConfig.baseUrl();
      this.setMessage('已保存，重启应用生效', KIND_OK);
    } catch (err) {
      const error: Error = err as Error;
      this.setMessage(error.message, KIND_ERROR);
    } finally {
      this.saving = false;
    }
  }

  /** 只读探针：GET /api/health，不带 Cookie / CSRF，不写缓存。 */
  async testConnection(): Promise<void> {
    if (this.testing) {
      return;
    }
    const url: string = this.normalizedUrl(this.baseUrlInput);
    if (!this.isValidUrl(url)) {
      this.setMessage('请先填写合法的后端基地址（http:// 或 https://）', KIND_ERROR);
      return;
    }
    this.testing = true;
    this.setMessage('正在测试连接…', KIND_INFO);
    const headers: Record<string, string> = { 'Accept': 'application/json' };
    const request = http.createHttp();
    try {
      const options: http.HttpRequestOptions = {
        method: http.RequestMethod.GET,
        header: headers,
        expectDataType: http.HttpDataType.STRING,
        connectTimeout: CONNECT_TIMEOUT_MS,
        readTimeout: READ_TIMEOUT_MS,
        extraData: ''
      };
      const response: http.HttpResponse = await request.request(url + ApiPaths.HEALTH, options);
      if (response.responseCode === http.ResponseCode.OK) {
        this.setMessage(`HTTP ${response.responseCode} · 连接正常`, KIND_OK);
      } else {
        this.setMessage(`HTTP ${response.responseCode} · 服务可达但返回异常状态`, KIND_ERROR);
      }
    } catch (err) {
      const error: BusinessError = err as BusinessError;
      this.setMessage(`连接失败：${error.message}`, KIND_ERROR);
    } finally {
      request.destroy();
      this.testing = false;
    }
  }

  @Builder
  effectiveCard() {
    Column({ space: 4 }) {
      Text('当前生效地址').fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_TERTIARY);
      Text(this.effectiveUrl)
        .fontSize(AppSize.FONT_BODY)
        .fontColor(AppColor.TEXT_PRIMARY)
        .width('100%');
      Text(`Mock 开关：${this.mockMode ? '开启' : '关闭'} · 修改后需重启应用生效`)
        .fontSize(AppSize.FONT_TINY)
        .fontColor(AppColor.TEXT_TERTIARY);
    }
    .width('100%')
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE_ALT)
    .borderRadius(AppSize.CARD_RADIUS)
    .alignItems(HorizontalAlign.Start);
  }

  @Builder
  formCard() {
    Column({ space: AppSize.GAP_MD }) {
      Row({ space: AppSize.GAP_MD }) {
        Column({ space: 2 }) {
          Text('使用 Mock 服务').fontSize(AppSize.FONT_BODY).fontColor(AppColor.TEXT_PRIMARY);
          Text('开启后请求 127.0.0.1:8787，不连真实后端')
            .fontSize(AppSize.FONT_TINY)
            .fontColor(AppColor.TEXT_TERTIARY);
        }
        .layoutWeight(1)
        .alignItems(HorizontalAlign.Start);

        Toggle({ type: ToggleType.Switch, isOn: this.mockMode })
          .selectedColor(AppColor.PRIMARY)
          .onChange((isOn: boolean) => {
            this.mockMode = isOn;
          });
      }
      .width('100%');

      Column({ space: 4 }) {
        Text('后端基地址').fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_TERTIARY);
        TextInput({ placeholder: 'http://192.168.1.10:8443', text: this.baseUrlInput })
          .height(AppSize.TOUCH_MIN)
          .fontSize(AppSize.FONT_SMALL)
          .borderRadius(AppSize.CARD_RADIUS)
          .onChange((value: string) => {
            this.baseUrlInput = value;
          });
      }
      .width('100%')
      .alignItems(HorizontalAlign.Start);

      Row({ space: AppSize.GAP_SM }) {
        Button(this.saving ? '保存中…' : '保存')
          .layoutWeight(1)
          .height(AppSize.TOUCH_MIN)
          .backgroundColor(AppColor.PRIMARY)
          .fontColor(AppColor.SURFACE)
          .enabled(!this.saving)
          .onClick(() => {
            this.save();
          });
        Button(this.testing ? '测试中…' : '测试连接')
          .layoutWeight(1)
          .height(AppSize.TOUCH_MIN)
          .backgroundColor(AppColor.SURFACE_ALT)
          .fontColor(AppColor.PRIMARY)
          .border({ width: 1, color: AppColor.BORDER })
          .enabled(!this.testing)
          .onClick(() => {
            this.testConnection();
          });
      }
      .width('100%');

      if (this.message.length > 0) {
        Text(this.message)
          .fontSize(AppSize.FONT_SMALL)
          .fontColor(this.messageColor())
          .width('100%');
      }
    }
    .width('100%')
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS)
    .alignItems(HorizontalAlign.Start);
  }

  build() {
    Column() {
      PageHeader({
        title: '联调环境',
        subtitle: '仅用于测试，不参与生产部署',
        showBack: true,
        onBack: () => {
          router.back();
        }
      });
      if (this.forbidden) {
        StateView({ state: ViewState.FORBIDDEN, message: FORBIDDEN_TEXT })
          .layoutWeight(1);
      } else {
        Scroll() {
          Column({ space: AppSize.GAP_MD }) {
            this.effectiveCard();
            this.formCard();
            Text('提示：真机无法访问 127.0.0.1（回环地址属于手机自身），联调请填写后端的局域网 IP 或域名；' +
              '生产环境一律使用 https，明文 http 仅供受控测试网络。')
              .fontSize(AppSize.FONT_TINY)
              .fontColor(AppColor.TEXT_TERTIARY);
            Text('本页不参与生产部署：正式交付版本不提供联调入口，也不下发任何控制指令。')
              .fontSize(AppSize.FONT_TINY)
              .fontColor(AppColor.TEXT_TERTIARY);
          }
          .padding(AppSize.PAGE_PADDING)
          .width('100%');
        }
        .layoutWeight(1);
      }
    }
    .width('100%')
    .height('100%')
    .backgroundColor(AppColor.BACKGROUND);
  }
}