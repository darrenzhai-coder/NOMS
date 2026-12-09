/** Quality grade presentation (ADR-0007 five values: good/suspect/bad/missing/unknown). */
import { AppColor } from './Theme';
import { QualityGrade } from './types/Common';

export class QualityUtil {
  /** Operator-facing label; unknown grades are never silently hidden. */
  static label(grade: string): string {
    if (grade === QualityGrade.GOOD) {
      return '良好';
    }
    if (grade === QualityGrade.SUSPECT) {
      return '可疑';
    }
    if (grade === QualityGrade.BAD) {
      return '异常';
    }
    if (grade === QualityGrade.MISSING) {
      return '缺失';
    }
    if (grade === QualityGrade.UNKNOWN) {
      return '未登记';
    }
    return '未登记状态';
  }

  /** Same palette as the Web client so status colour semantics stay identical. */
  static color(grade: string): string {
    if (grade === QualityGrade.GOOD) {
      return AppColor.SUCCESS;
    }
    if (grade === QualityGrade.SUSPECT) {
      return AppColor.WARNING;
    }
    if (grade === QualityGrade.BAD) {
      return AppColor.DANGER;
    }
    return AppColor.NEUTRAL;
  }
}