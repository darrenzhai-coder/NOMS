/** Card: today's attention equipment (2x4). */
const attentionStorage = new LocalStorage();

@Entry(attentionStorage)
@Component
struct AttentionCard {
  @LocalStorageProp('title') title: string = '今日关注设备';
  @LocalStorageProp('lines') lines: string = '加载中…';

  build() {
    Column({ space: 6 }) {
      Row() {
        Text(this.title).fontSize(15).fontWeight(FontWeight.Medium).fontColor('#1A1A1A');
        Text('NOM').fontSize(10).fontColor('#8A939C');
      }
      .width('100%')
      .justifyContent(FlexAlign.SpaceBetween);

      Text(this.lines)
        .fontSize(12)
        .lineHeight(18)
        .fontColor('#5B6570')
        .width('100%');

      Text('数据源：离线缓存')
        .fontSize(9)
        .fontColor('#8A939C')
        .width('100%');
    }
    .width('100%')
    .height('100%')
    .padding(12)
    .backgroundColor('#FFFFFF')
    .borderRadius(12);
  }
}