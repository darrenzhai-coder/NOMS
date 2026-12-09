import { AbilityConstant, UIAbility, Want } from '@kit.AbilityKit';
import { hilog } from '@kit.PerformanceAnalysisKit';
import { window } from '@kit.ArkUI';
import { AuthKeys } from '../state/AuthStore';

const DOMAIN = 0x0000;

export default class EntryAbility extends UIAbility {
  onCreate(want: Want, launchParam: AbilityConstant.LaunchParam): void {
    hilog.info(DOMAIN, 'NOM', '%{public}s', 'EntryAbility onCreate');
    AppStorage.setOrCreate(AuthKeys.LAST_ACTIVE, 0);
    AppStorage.setOrCreate('auth.backgroundAt', 0);
  }

  onWindowStageCreate(windowStage: window.WindowStage): void {
    windowStage.loadContent('pages/Index', (err) => {
      if (err.code) {
        hilog.error(DOMAIN, 'NOM', 'Failed to load the content. Cause: %{public}s', JSON.stringify(err));
        return;
      }
      hilog.info(DOMAIN, 'NOM', 'Succeeded in loading the content.');
    });
  }

  onForeground(): void {
    AppStorage.setOrCreate('auth.backgroundAt', 0);
  }

  onBackground(): void {
    AppStorage.setOrCreate('auth.backgroundAt', Date.now());
  }
}