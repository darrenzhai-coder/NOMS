/** Card: health distribution (2x4). */
const healthCardStorage = new LocalStorage();

@Entry(healthCardStorage)
@Component
struct HealthDistributionCard {
  @LocalStorageProp('title') title: string = '健康分布';
  @LocalStorageProp('lines') lines: string = '加载中…';

  build() {
    Column({ space: 6 }) {
      Text(this.title).fontSize(15).fontWeight(FontWeight.Medium).fontColor('#1A1A1A');
      Text(this.lines)
        .fontSize(12)
        .lineHeight(18)
        .fontColor('#5B6570')
        .width('100%');
      Text('等级阈值由后端配置（80/60/40/20）')
        .fontSize(9)
        .fontColor('#8A939C')
        .width('100%');
    }
    .width('100%')
    .height('100%')
    .padding(12)
    .backgroundColor('#FFFFFF')
    .borderRadius(12)
    .alignItems(HorizontalAlign.Start);
  }
}