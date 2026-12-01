import { logger } from "../lib/logger";
import type { Issue } from "./issueStore";

export function notifyAssignee(issue: Issue): void {
  if (!issue.assignee) return;
  // Email is not wired up yet, so the notification is only logged.
  logger.info({ issue: issue.id, to: issue.assignee }, "assignee notified");
}
