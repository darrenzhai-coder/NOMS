/** Card: warning statistics (2x2). Shows counts only, no equipment details. */
const warningStorage = new LocalStorage();

@Entry(warningStorage)
@Component
struct WarningStatsCard {
  @LocalStorageProp('title') title: string = '预警统计';
  @LocalStorageProp('lines') lines: string = '加载中…';

  build() {
    Column({ space: 6 }) {
      Text(this.title).fontSize(15).fontWeight(FontWeight.Medium).fontColor('#1A1A1A');
      Text(this.lines)
        .fontSize(12)
        .lineHeight(17)
        .fontColor('#5B6570')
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