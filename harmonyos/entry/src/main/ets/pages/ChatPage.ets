/** Assistant Q&A (HM-KB-02). Expression layer only; never drives decisions. */
import { KbService } from '../services/KbService';
import { ApiError } from '../network/ApiError';
import { AppColor, AppSize } from '../common/Theme';
import { ViewState } from '../common/types/Common';
import { ChatAnswer, ChatStatusLabel } from '../common/types/Kb';
import { PageHeader } from '../components/PageHeader';
import { ComplianceNotice } from '../components/ComplianceNotice';
import { StateView } from '../components/StateView';
import { router } from '@kit.ArkUI';
import { RouteGuard } from '../security/RouteGuard';

@Entry
@Component
struct ChatPage {
  @State question: string = '';
  @State answer: ChatAnswer | null = null;
  @State state: string = ViewState.EMPTY;
  @State errorText: string = '';
  @State loading: boolean = false;

  aboutToAppear(): void {
    if (!RouteGuard.ensureAuthenticated()) {
      return;
    }
  }

  async ask(): Promise<void> {
    if (this.question.trim().length === 0) {
      return;
    }
    this.loading = true;
    this.errorText = '';
    try {
      const answer: ChatAnswer = await KbService.chat(this.question.trim());
      this.answer = answer;
      this.state = ViewState.READY;
    } catch (err) {
      const error: ApiError = err as ApiError;
      this.errorText = error.code === 404
        ? '后端暂未提供问答接口（待确认）。LLM 仅用于表述层，未接入时按模板回答。'
        : error.hint();
      this.state = ViewState.ERROR;
    } finally {
      this.loading = false;
    }
  }

  build() {
    Column() {
      PageHeader({
        title: '运维助手',
        subtitle: '仅表述层 · 不参与故障判定与健康评分',
        showBack: true,
        onBack: () => {
          router.back();
        }
      });
      Column({ space: AppSize.GAP_MD }) {
        Column({ space: AppSize.GAP_SM }) {
          TextInput({ placeholder: '例如：主泵振动异常应查阅哪份规程？', text: this.question })
            .height(AppSize.TOUCH_MIN)
            .onChange((value: string) => {
              this.question = value;
            });
          Button(this.loading ? '查询中…' : '提问')
            .width('100%')
            .height(AppSize.TOUCH_MIN)
            .backgroundColor(AppColor.PRIMARY)
            .enabled(!this.loading)
            .onClick(() => {
              this.ask();
            });
        }
        .padding(AppSize.CARD_PADDING)
        .backgroundColor(AppColor.SURFACE)
        .borderRadius(AppSize.CARD_RADIUS)
        .width('100%');

        if (this.state === ViewState.READY && this.answer !== null) {
          Column({ space: AppSize.GAP_SM }) {
            Text(ChatStatusLabel.label(this.answer.status))
              .fontSize(AppSize.FONT_TINY)
              .fontColor(AppColor.PRIMARY);
            Text(this.answer.answer)
              .fontSize(AppSize.FONT_BODY)
              .lineHeight(22)
              .fontColor(AppColor.TEXT_PRIMARY);
            Text('引用来源').fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_TERTIARY);
            if (this.answer.references.length === 0) {
              Text('未检索到依据，结论待确认').fontSize(AppSize.FONT_SMALL).fontColor(AppColor.WARNING);
            }
            ForEach(this.answer.references, (ref: string, index: number) => {
              Text(`· ${ref}`).fontSize(AppSize.FONT_SMALL).fontColor(AppColor.TEXT_SECONDARY);
            }, (ref: string, index: number) => `${index}`);
          }
          .width('100%')
          .padding(AppSize.CARD_PADDING)
          .backgroundColor(AppColor.SURFACE)
          .borderRadius(AppSize.CARD_RADIUS)
          .alignItems(HorizontalAlign.Start);
        } else if (this.state === ViewState.ERROR) {
          StateView({ state: ViewState.ERROR, message: this.errorText, onRetry: () => { this.ask(); } });
        } else {
          Text('提问结果会标注引用来源；无依据时明确提示“未检索到/待确认”。')
            .fontSize(AppSize.FONT_SMALL)
            .fontColor(AppColor.TEXT_TERTIARY);
        }
        ComplianceNotice({ compact: true });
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