/** Knowledge base search (HM-KB-01) with offline cache. */
import { router } from '@kit.ArkUI';
import { KbService } from '../services/KbService';
import { ApiError } from '../network/ApiError';
import { AppColor, AppSize } from '../common/Theme';
import { ViewState } from '../common/types/Common';
import { KbEntry } from '../common/types/Kb';
import { CacheStore } from '../storage/CacheStore';
import { PageHeader } from '../components/PageHeader';
import { StateView } from '../components/StateView';
import { RouteGuard } from '../security/RouteGuard';

const CACHE_KEY: string = 'kb';

@Entry
@Component
struct KbPage {
  @State state: string = ViewState.LOADING;
  @State errorText: string = '';
  @State keyword: string = '';
  @State items: KbEntry[] = [];
  @State selected: KbEntry | null = null;
  @State offline: boolean = false;
  @State cachedAt: number = 0;

  aboutToAppear(): void {
    if (!RouteGuard.ensureAuthenticated()) {
      return;
    }
    this.loadEntries();
  }

  async loadEntries(): Promise<void> {
    this.state = ViewState.LOADING;
    try {
      const items: KbEntry[] = await KbService.entries('');
      this.items = items;
      await CacheStore.put(CACHE_KEY, JSON.stringify(items));
      this.state = items.length === 0 ? ViewState.EMPTY : ViewState.READY;
    } catch (err) {
      const cached = await CacheStore.get(CACHE_KEY);
      if (cached !== null) {
        this.items = JSON.parse(cached.payload) as KbEntry[];
        this.offline = true;
        this.cachedAt = cached.savedAt;
        this.state = ViewState.READY;
        return;
      }
      const error: ApiError = err as ApiError;
      this.errorText = error.code === 404
        ? '后端暂未提供知识库接口（待确认），H4 联调时接入'
        : error.hint();
      this.state = ViewState.ERROR;
    }
  }

  async search(): Promise<void> {
    if (this.keyword.trim().length === 0) {
      await this.loadEntries();
      return;
    }
    this.state = ViewState.LOADING;
    try {
      const items: KbEntry[] = await KbService.search(this.keyword.trim(), '');
      this.items = items;
      this.state = items.length === 0 ? ViewState.EMPTY : ViewState.READY;
    } catch (err) {
      const error: ApiError = err as ApiError;
      this.errorText = error.code === 404 ? '后端暂未提供知识库检索接口（待确认）' : error.hint();
      this.state = ViewState.ERROR;
    }
  }

  @Builder
  entryCard(entry: KbEntry) {
    Column({ space: 4 }) {
      Row({ space: 6 }) {
        Text(entry.category.length > 0 ? entry.category : '未分类')
          .fontSize(AppSize.FONT_TINY)
          .fontColor(AppColor.PRIMARY)
          .padding({ left: 6, right: 6, top: 2, bottom: 2 })
          .backgroundColor(AppColor.PRIMARY_LIGHT)
          .borderRadius(4);
        Text(entry.title).fontSize(AppSize.FONT_BODY).fontWeight(FontWeight.Medium).layoutWeight(1);
      }
      .width('100%');
      Text(entry.snippet).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_SECONDARY).maxLines(2);
      Text(entry.updatedAt).fontSize(AppSize.FONT_TINY).fontColor(AppColor.TEXT_TERTIARY);
    }
    .width('100%')
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS)
    .alignItems(HorizontalAlign.Start)
    .onClick(() => {
      this.selected = entry;
    });
  }

  build() {
    Column() {
      PageHeader({
        title: '运维知识库',
        subtitle: this.offline ? `离线缓存 · ${CacheStore.ageLabel(this.cachedAt)}` : '规程 / 手册 / 案例',
        showBack: true,
        onBack: () => {
          if (this.selected !== null) {
            this.selected = null;
          } else {
            router.back();
          }
        }
      });

      Column({ space: AppSize.GAP_MD }) {
        Row({ space: AppSize.GAP_SM }) {
          TextInput({ placeholder: '搜索规程、案例关键词', text: this.keyword })
            .layoutWeight(1)
            .height(AppSize.TOUCH_MIN)
            .onChange((value: string) => {
              this.keyword = value;
            });
          Button('搜索')
            .height(AppSize.TOUCH_MIN)
            .backgroundColor(AppColor.PRIMARY)
            .onClick(() => {
              this.search();
            });
        }
        .width('100%');

        if (this.selected !== null) {
          Scroll() {
            Column({ space: AppSize.GAP_SM }) {
              Text(this.selected.title).fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Bold);
              Text(this.selected.content !== undefined && this.selected.content.length > 0
                ? this.selected.content
                : this.selected.snippet)
                .fontSize(AppSize.FONT_BODY)
                .fontColor(AppColor.TEXT_PRIMARY)
                .lineHeight(22);
              Button('返回列表')
                .height(38)
                .backgroundColor(AppColor.SURFACE_ALT)
                .fontColor(AppColor.TEXT_SECONDARY)
                .onClick(() => {
                  this.selected = null;
                });
            }
            .padding(AppSize.CARD_PADDING)
            .backgroundColor(AppColor.SURFACE)
            .borderRadius(AppSize.CARD_RADIUS)
            .alignItems(HorizontalAlign.Start)
            .width('100%');
          }
          .layoutWeight(1);
        } else if (this.state === ViewState.READY) {
          List({ space: AppSize.GAP_SM }) {
            ForEach(this.items, (entry: KbEntry) => {
              ListItem() {
                this.entryCard(entry);
              }
            }, (entry: KbEntry) => entry.id);
          }
          .layoutWeight(1)
          .width('100%');
        } else {
          StateView({
            state: this.state,
            message: this.errorText,
            onRetry: () => {
              this.loadEntries();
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
