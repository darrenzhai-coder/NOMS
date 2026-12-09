/** App entry: restore session then route to login or main. */
import { router } from '@kit.ArkUI';
import { common } from '@kit.AbilityKit';
import { AuthStore } from '../state/AuthStore';
import { CacheStore } from '../storage/CacheStore';
import { DevConfigStore } from '../storage/DevConfigStore';
import { HttpClient } from '../network/HttpClient';
import { ViewState } from '../common/types/Common';
import { StateView } from '../components/StateView';
import { AppConfig } from '../common/AppConfig';

@Entry
@Component
struct Index {
  @State state: string = ViewState.LOADING;
  @State message: string = '';

  aboutToAppear(): void {
    this.bootstrap();
  }

  async bootstrap(): Promise<void> {
    try {
      const context = getContext(this) as common.Context;
      await CacheStore.init(context);
      // 联调配置必须先于任何网络请求载入，否则 baseUrl() 会回退到构建期默认值。
      await DevConfigStore.init(context);
      await DevConfigStore.load();
      HttpClient.setUnauthorizedListener(() => {
        AuthStore.logoutLocal();
        router.replaceUrl({ url: 'pages/LoginPage' });
      });
      const restored: boolean = await AuthStore.restoreSession();
      if (restored) {
        router.replaceUrl({ url: 'pages/MainPage' });
      } else {
        router.replaceUrl({ url: 'pages/LoginPage' });
      }
    } catch (err) {
      this.message = `启动失败：${AppConfig.APP_NAME}`;
      this.state = ViewState.ERROR;
    }
  }

  build() {
    Column() {
      StateView({ state: this.state, message: this.message })
    }
    .width('100%')
    .height('100%')
    .backgroundColor('#F4F6F9');
  }
}