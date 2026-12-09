/** Scan equipment code (HM-SCAN-01): Scan Kit with manual fallback. */
import { router } from '@kit.ArkUI';
import { common } from '@kit.AbilityKit';
import { scanBarcode, scanCore } from '@kit.ScanKit';
import { EquipmentService } from '../services/EquipmentService';
import { EquipmentSummary } from '../common/types/Equipment';
import { AppColor, AppSize } from '../common/Theme';
import { PageHeader } from '../components/PageHeader';
import { RouteGuard } from '../security/RouteGuard';

@Entry
@Component
struct ScanPage {
  @State manualCode: string = '';
  @State message: string = '';
  @State scanning: boolean = false;

  aboutToAppear(): void {
    if (!RouteGuard.ensureAuthenticated()) {
      return;
    }
  }

  async scan(): Promise<void> {
    this.scanning = true;
    this.message = '';
    try {
      const context = getContext(this) as common.Context;
      const result = await scanBarcode.startScanForResult(context, {
        scanTypes: [scanCore.ScanType.ALL],
        enableMultiMode: true,
        enableAlbum: true
      });
      this.message = `扫码结果：${result.originalValue}`;
      await this.locate(result.originalValue);
    } catch (err) {
      this.message = '扫码未完成，可手动输入设备编码';
    } finally {
      this.scanning = false;
    }
  }

  async locate(code: string): Promise<void> {
    const trimmed: string = code.trim();
    if (trimmed.length === 0) {
      this.message = '请输入设备编码';
      return;
    }
    try {
      const items: EquipmentSummary[] = await EquipmentService.listAll();
      const needle: string = trimmed.toLowerCase();
      for (const item of items) {
        if (item.code.toLowerCase() === needle || item.code.toLowerCase().indexOf(needle) >= 0) {
          router.replaceUrl({ url: 'pages/EquipmentDetailPage', params: { id: item.id } });
          return;
        }
      }
      this.message = `未找到编码为 ${trimmed} 的设备`;
    } catch (err) {
      this.message = '设备查询失败，请确认网络或 Mock 服务';
    }
  }

  build() {
    Column() {
      PageHeader({
        title: '扫码录入设备',
        subtitle: '识别设备编码/二维码，快速定位设备 360',
        showBack: true,
        onBack: () => {
          router.back();
        }
      });
      Column({ space: AppSize.GAP_MD }) {
        Column({ space: AppSize.GAP_SM }) {
          Text('扫码').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
          Text('调用系统扫码能力；若设备无摄像头或权限被拒绝，可使用下方手动输入。')
            .fontSize(AppSize.FONT_SMALL)
            .fontColor(AppColor.TEXT_SECONDARY);
          Button(this.scanning ? '扫码中…' : '打开扫码')
            .width('100%')
            .height(AppSize.TOUCH_MIN)
            .backgroundColor(AppColor.PRIMARY)
            .enabled(!this.scanning)
            .onClick(() => {
              this.scan();
            });
        }
        .width('100%')
        .padding(AppSize.CARD_PADDING)
        .backgroundColor(AppColor.SURFACE)
        .borderRadius(AppSize.CARD_RADIUS)
        .alignItems(HorizontalAlign.Start);

        Column({ space: AppSize.GAP_SM }) {
          Text('手动输入编码').fontSize(AppSize.FONT_H3).fontWeight(FontWeight.Medium);
          TextInput({ placeholder: '例如 RCP-001', text: this.manualCode })
            .height(AppSize.TOUCH_MIN)
            .onChange((value: string) => {
              this.manualCode = value;
            });
          Button('定位设备')
            .width('100%')
            .height(AppSize.TOUCH_MIN)
            .backgroundColor(AppColor.PRIMARY_LIGHT)
            .fontColor(AppColor.PRIMARY)
            .onClick(() => {
              this.locate(this.manualCode);
            });
        }
        .width('100%')
        .padding(AppSize.CARD_PADDING)
        .backgroundColor(AppColor.SURFACE)
        .borderRadius(AppSize.CARD_RADIUS)
        .alignItems(HorizontalAlign.Start);

        if (this.message.length > 0) {
          Text(this.message).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.WARNING);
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