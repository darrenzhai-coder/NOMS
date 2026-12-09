/** Home dashboard (HM-DASH-01) with offline cache fallback. */
import { router } from '@kit.ArkUI';
import { DashboardService } from '../services/DashboardService';
import { ApiError } from '../network/ApiError';
import { AppColor, AppSize } from '../common/Theme';
import { ViewState } from '../common/types/Common';
import {
  DashboardOverview,
  HealthBucket,
  HealthDistribution,
  HealthDistributionUtil,
  HealthLevelUtil,
  TrendPoint
} from '../common/types/Dashboard';
import { EquipmentSummary } from '../common/types/Equipment';
import { WarningStats } from '../common/types/Warning';
import { CacheStore } from '../storage/CacheStore';
import { StateView } from '../components/StateView';
import { KpiCard } from '../components/KpiCard';
import { TrendBars } from '../components/TrendBars';
import { StatusBadge, BadgeMapper, BadgeSpec } from '../components/StatusBadge';
import { ComplianceNotice } from '../components/ComplianceNotice';

interface DashboardSnapshot {
  overview: DashboardOverview;
  devices: EquipmentSummary[];
  warningStats: WarningStats;
}

const CACHE_KEY: string = 'dashboard';

@Component
export struct DashboardView {
  @State state: string = ViewState.LOADING;
  @State errorText: string = '';
  @State offline: boolean = false;
  @State refreshing: boolean = false;
  @State cachedAt: number = 0;
  @State overview: DashboardOverview = {
    healthDistribution: { HEALTHY: 0, DEGRADED: 0, AT_RISK: 0, CRITICAL: 0, FAILED: 0 },
    trend: [],
    totalEquipment: 0,
    runningEquipment: 0,
    totalWarnings: 0,
    avgHealth: 0
  };
  @State devices: EquipmentSummary[] = [];
  @State warningStats: WarningStats = { critical: 0, major: 0, minor: 0, info: 0 };

  aboutToAppear(): void {
    this.load();
  }

  async load(): Promise<void> {
    this.state = ViewState.LOADING;
    this.offline = false;
    try {
      const overview: DashboardOverview = await DashboardService.overview();
      const devices: EquipmentSummary[] = await DashboardService.attention();
      const stats: WarningStats = await DashboardService.warningStats();
      this.overview = overview;
      this.devices = devices;
      this.warningStats = stats;
      const snapshot: DashboardSnapshot = { overview: overview, devices: devices, warningStats: stats };
      await CacheStore.put(CACHE_KEY, JSON.stringify(snapshot));
      this.state = ViewState.READY;
    } catch (err) {
      const cached = await CacheStore.get(CACHE_KEY);
      if (cached !== null) {
        const snapshot = JSON.parse(cached.payload) as DashboardSnapshot;
        this.overview = snapshot.overview;
        this.devices = snapshot.devices;
        this.warningStats = snapshot.warningStats;
        this.cachedAt = cached.savedAt;
        this.offline = true;
        this.state = ViewState.READY;
      } else {
        const error: ApiError = err as ApiError;
        this.errorText = error.hint();
        this.state = ViewState.ERROR;
      }
    } finally {
      this.refreshing = false;
    }
  }

  private buckets(): HealthBucket[] {
    return HealthDistributionUtil.toBuckets(this.overview.healthDistribution);
  }

  private totalBuckets(): number {
    return HealthDistributionUtil.total(this.overview.healthDistribution);
  }

  private percent(count: number): number {
    const total: number = this.totalBuckets();
    return total === 0 ? 0 : Math.round(count * 100 / total);
  }

  private levelColor(level: string): string {
    return HealthLevelUtil.color(level);
  }

  @Builder
  header() {
    Column({ space: 4 }) {
      Row() {
        Column({ space: 2 }) {
          Text('今日态势').fontSize(AppSize.FONT_H2).fontWeight(FontWeight.Bold).fontColor(AppColor.TEXT_PRIMARY);
          Text(`${this.overview.totalEquipment} 台设备 · ${this.overview.runningEquipment} 台运行中`)
            .fontSize(AppSize.FONT_SMALL)
            .fontColor(AppColor.TEXT_SECONDARY);
        }
        .layoutWeight(1)
        .alignItems(HorizontalAlign.Start);
        Button('刷新')
          .fontSize(AppSize.FONT_SMALL)
          .height(32)
          .backgroundColor(AppColor.PRIMARY_LIGHT)
          .fontColor(AppColor.PRIMARY)
          .onClick(() => {
            this.load();
          });
      }
      if (this.offline) {
        Text(`离线缓存 · 数据保存于 ${CacheStore.ageLabel(this.cachedAt)}${CacheStore.isStale(this.cachedAt) ? ' · 数据可能已过期' : ''}`)
          .fontSize(AppSize.FONT_TINY)
          .fontColor(AppColor.WARNING)
          .width('100%');
      }
      Text('数据源：仿真数据（data_source=simulation）')
        .fontSize(AppSize.FONT_TINY)
        .fontColor(AppColor.TEXT_TERTIARY);
    }
    .width('100%')
    .alignItems(HorizontalAlign.Start);
  }

  @Builder
  kpiRow() {
    Row({ space: AppSize.GAP_MD }) {
      KpiCard({ label: '设备总数', value: `${this.overview.totalEquipment}`, unit: '台', tone: 'primary' });
      KpiCard({
        label: '平均健康',
        value: this.overview.avgHealth.toFixed(1),
        unit: '分',
        tone: this.overview.avgHealth >= 80 ? 'success' : this.overview.avgHealth >= 60 ? 'warning' : 'danger'
      });
    }
    .width('100%');
    Row({ space: AppSize.GAP_MD }) {
      KpiCard({ label: '未处理预警', value: `${this.overview.totalWarnings}`, unit: '条', tone: 'danger' });
      KpiCard({ label: '运行中', value: `${this.overview.runningEquipment}`, unit: '台', tone: 'success' });
    }
    .width('100%');
  }

  @Builder
  distributionCard() {
    Column({ space: AppSize.GAP_SM }) {
      Text('健康分布').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
      ForEach(this.buckets(), (bucket: HealthBucket) => {
        Row({ space: AppSize.GAP_SM }) {
          Text(HealthLevelUtil.label(bucket.level))
            .fontSize(AppSize.FONT_SMALL)
            .fontColor(AppColor.TEXT_SECONDARY)
            .width(48);
          Row() {
            Row()
              .width(`${Math.max(this.percent(bucket.count), bucket.count > 0 ? 2 : 0)}%`)
              .height(10)
              .backgroundColor(this.levelColor(bucket.level))
              .borderRadius(5);
          }
          .layoutWeight(1)
          .height(10)
          .backgroundColor(AppColor.SURFACE_ALT)
          .borderRadius(5);
          Text(`${bucket.count}`).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_PRIMARY).width(28);
        }
        .width('100%');
      }, (bucket: HealthBucket) => bucket.level);
      Text('健康分区间由后端配置驱动（80/60/40/20）')
        .fontSize(AppSize.FONT_TINY)
        .fontColor(AppColor.TEXT_TERTIARY);
    }
    .width('100%')
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS)
    .shadow({ radius: AppSize.CARD_SHADOW_RADIUS, color: AppSize.CARD_SHADOW_COLOR, offsetY: AppSize.CARD_SHADOW_OFFSET_Y });
  }

  @Builder
  warningStatsCard() {
    Column({ space: AppSize.GAP_SM }) {
      Text('预警统计').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
      Row({ space: AppSize.GAP_SM }) {
        this.levelTile('严重', this.warningStats.critical, AppColor.LEVEL_CRITICAL_FG, AppColor.LEVEL_CRITICAL_BG);
        this.levelTile('重要', this.warningStats.major, AppColor.LEVEL_MAJOR_FG, AppColor.LEVEL_MAJOR_BG);
      }
      .width('100%');
      Row({ space: AppSize.GAP_SM }) {
        this.levelTile('一般', this.warningStats.minor, AppColor.LEVEL_MINOR_FG, AppColor.LEVEL_MINOR_BG);
        this.levelTile('提示', this.warningStats.info, AppColor.LEVEL_INFO_FG, AppColor.LEVEL_INFO_BG);
      }
      .width('100%');
    }
    .width('100%')
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS)
    .shadow({ radius: AppSize.CARD_SHADOW_RADIUS, color: AppSize.CARD_SHADOW_COLOR, offsetY: AppSize.CARD_SHADOW_OFFSET_Y });
  }

  @Builder
  levelTile(label: string, count: number, fg: string, bg: string) {
    Column({ space: 2 }) {
      Text(`${count}`).fontSize(20).fontWeight(FontWeight.Bold).fontColor(fg);
      Text(label).fontSize(AppSize.FONT_TINY).fontColor(fg);
    }
    .layoutWeight(1)
    .padding(10)
    .backgroundColor(bg)
    .borderRadius(8);
  }

  @Builder
  attentionCard() {
    Column({ space: AppSize.GAP_SM }) {
      Text('今日关注设备（健康分升序）').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
      if (this.devices.length === 0) {
        Text('暂无关注设备').fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_TERTIARY);
      }
      ForEach(this.devices, (device: EquipmentSummary) => {
        Row({ space: AppSize.GAP_SM }) {
          Column({ space: 2 }) {
            Text(device.name).fontSize(AppSize.FONT_BODY).fontWeight(FontWeight.Medium);
            Text(`${device.code} · ${device.location}`).fontSize(AppSize.FONT_TINY).fontColor(AppColor.TEXT_TERTIARY);
          }
          .layoutWeight(1)
          .alignItems(HorizontalAlign.Start);
          Column({ space: 2 }) {
            Text(`${device.healthScore}`).fontSize(18).fontWeight(FontWeight.Bold)
              .fontColor(HealthLevelUtil.color(HealthLevelUtil.fromScore(device.healthScore)));
            StatusBadge({
              shape: BadgeMapper.forHealth(device.healthScore, device.healthLabel).shape,
              text: BadgeMapper.forHealth(device.healthScore, device.healthLabel).text,
              textColor: BadgeMapper.forHealth(device.healthScore, device.healthLabel).color,
              badgeColor: BadgeMapper.forHealth(device.healthScore, device.healthLabel).background
            });
          }
          .alignItems(HorizontalAlign.End);
        }
        .width('100%')
        .padding({ top: 8, bottom: 8 })
        .border({ width: { bottom: 1 }, color: AppColor.DIVIDER })
        .onClick(() => {
          router.pushUrl({ url: 'pages/EquipmentDetailPage', params: { id: device.id } });
        });
      }, (device: EquipmentSummary) => device.id);
    }
    .width('100%')
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS)
    .shadow({ radius: AppSize.CARD_SHADOW_RADIUS, color: AppSize.CARD_SHADOW_COLOR, offsetY: AppSize.CARD_SHADOW_OFFSET_Y });
  }

  @Builder
  trendCard() {
    Column({ space: AppSize.GAP_SM }) {
      Text('近 7 天健康趋势').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
      TrendBars({ points: this.overview.trend });
    }
    .width('100%')
    .padding(AppSize.CARD_PADDING)
    .backgroundColor(AppColor.SURFACE)
    .borderRadius(AppSize.CARD_RADIUS)
    .shadow({ radius: AppSize.CARD_SHADOW_RADIUS, color: AppSize.CARD_SHADOW_COLOR, offsetY: AppSize.CARD_SHADOW_OFFSET_Y });
  }

  build() {
    Column() {
      if (this.state === ViewState.READY) {
        Refresh({ refreshing: $$this.refreshing }) {
          Scroll() {
            Column({ space: AppSize.GAP_MD }) {
              this.header();
              this.kpiRow();
              this.distributionCard();
              this.warningStatsCard();
              this.attentionCard();
              this.trendCard();
              ComplianceNotice({ compact: true });
            }
            .padding(AppSize.PAGE_PADDING)
            .width('100%');
          }
          .width('100%')
          .height('100%')
          .scrollBar(BarState.Auto);
        }
        .layoutWeight(1)
        .width('100%')
        .onRefreshing(() => {
          this.load();
        });
      } else {
        StateView({ state: this.state, message: this.errorText, onRetry: () => { this.load(); } })
          .layoutWeight(1);
      }
    }
    .width('100%')
    .height('100%')
    .backgroundColor(AppColor.BACKGROUND);
  }
}