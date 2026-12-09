/** Health ranking (HM-HEAL-01): all equipment sorted by health score. */
import { router } from '@kit.ArkUI';
import { EquipmentService } from '../services/EquipmentService';
import { ApiError } from '../network/ApiError';
import { AppColor, AppSize } from '../common/Theme';
import { ViewState } from '../common/types/Common';
import { EquipmentSummary } from '../common/types/Equipment';
import { HealthLevelUtil } from '../common/types/Dashboard';
import { CacheStore } from '../storage/CacheStore';
import { PageHeader } from '../components/PageHeader';
import { StateView } from '../components/StateView';
import { RouteGuard } from '../security/RouteGuard';

const CACHE_KEY: string = 'equipment';

@Entry
@Component
struct HealthListPage {
  @State state: string = ViewState.LOADING;
  @State errorText: string = '';
  @State offline: boolean = false;
  @State items: EquipmentSummary[] = [];
  @State levelFilter: string = '';

  aboutToAppear(): void {
    if (!RouteGuard.ensureAuthenticated()) {
      return;
    }
    this.load();
  }

  async load(): Promise<void> {
    this.state = ViewState.LOADING;
    try {
      const items: EquipmentSummary[] = await EquipmentService.listAll();
      this.items = EquipmentService.healthRanking(items);
      this.state = this.items.length === 0 ? ViewState.EMPTY : ViewState.READY;
    } catch (err) {
      const cached = await CacheStore.get(CACHE_KEY);
      if (cached !== null) {
        const items: EquipmentSummary[] = JSON.parse(cached.payload) as EquipmentSummary[];
        this.items = EquipmentService.healthRanking(items);
        this.offline = true;
        this.state = ViewState.READY;
      } else {
        const error: ApiError = err as ApiError;
        this.errorText = error.hint();
        this.state = ViewState.ERROR;
      }
    }
  }

  private visible(): EquipmentSummary[] {
    if (this.levelFilter.length === 0) {
      return this.items;
    }
    const result: EquipmentSummary[] = [];
    for (const item of this.items) {
      if (HealthLevelUtil.fromScore(item.healthScore) === this.levelFilter) {
        result.push(item);
      }
    }
    return result;
  }

  @Builder
  chip(label: string, level: string) {
    Button(label)
      .fontSize(AppSize.FONT_TINY)
      .height(30)
      .backgroundColor(this.levelFilter === level ? AppColor.PRIMARY : AppColor.SURFACE)
      .fontColor(this.levelFilter === level ? AppColor.SURFACE : AppColor.TEXT_SECONDARY)
      .border({ width: 1, color: AppColor.BORDER })
      .onClick(() => {
        this.levelFilter = this.levelFilter === level ? '' : level;
      });
  }

  build() {
    Column() {
      PageHeader({
        title: '健康评分速查',
        subtitle: this.offline ? '离线缓存数据' : '按健康分升序 · 点击查看设备 360',
        showBack: true,
        onBack: () => {
          router.back();
        }
      });
      Column({ space: AppSize.GAP_MD }) {
        Row({ space: AppSize.GAP_SM }) {
          this.chip('健康', 'HEALTHY');
          this.chip('退化', 'DEGRADED');
          this.chip('风险', 'AT_RISK');
          this.chip('严重', 'CRITICAL');
          this.chip('失效', 'FAILED');
        }
        .width('100%');

        if (this.state === ViewState.READY) {
          List({ space: AppSize.GAP_SM }) {
            ForEach(this.visible(), (item: EquipmentSummary) => {
              ListItem() {
                Row({ space: AppSize.GAP_MD }) {
                  Text(`${item.healthScore}`)
                    .width(44)
                    .fontSize(20)
                    .fontWeight(FontWeight.Bold)
                    .fontColor(HealthLevelUtil.color(HealthLevelUtil.fromScore(item.healthScore)));
                  Column({ space: 2 }) {
                    Text(item.name).fontSize(AppSize.FONT_BODY).fontWeight(FontWeight.Medium);
                    Text(`${item.code} · ${HealthLevelUtil.label(HealthLevelUtil.fromScore(item.healthScore))}`)
                      .fontSize(AppSize.FONT_TINY)
                      .fontColor(AppColor.TEXT_TERTIARY);
                  }
                  .layoutWeight(1)
                  .alignItems(HorizontalAlign.Start);
                  Text(item.warningCount > 0 ? `⚠ ${item.warningCount}` : '')
                    .fontSize(AppSize.FONT_SMALL)
                    .fontColor(AppColor.WARNING);
                }
                .width('100%')
                .padding(AppSize.CARD_PADDING)
                .backgroundColor(AppColor.SURFACE)
                .borderRadius(AppSize.CARD_RADIUS)
                .onClick(() => {
                  router.pushUrl({ url: 'pages/EquipmentDetailPage', params: { id: item.id } });
                });
              }
            }, (item: EquipmentSummary) => item.id);
          }
          .layoutWeight(1)
          .width('100%');
        } else {
          StateView({
            state: this.state,
            message: this.errorText,
            onRetry: () => {
              this.load();
            }
          })
            .layoutWeight(1);
        }
      }
      .padding(AppSize.PAGE_PADDING)
      .layoutWeight(1)
      .width('100%');
    }
    .width('100%')
    .height('100%')
    .backgroundColor(AppColor.BACKGROUND);
  }
}