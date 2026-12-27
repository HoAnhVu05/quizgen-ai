import type { RegisterFn } from './examCommandsHelpers';
import { registerExamGenerateCommand } from './examCommandsGenerate';
import { registerExamReviewCommand } from './examCommandsReview';
import { registerExamExportCommand } from './examCommandsExport';

/**
 * Đăng ký nhóm lệnh Đề thi (`exam.generate`, `exam.review`, `exam.export`).
 */
export function registerExamCommands(register: RegisterFn): void {
  registerExamGenerateCommand(register);
  registerExamReviewCommand(register);
  registerExamExportCommand(register);
}
