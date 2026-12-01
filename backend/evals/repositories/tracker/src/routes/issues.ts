import { Router } from "express";
import { z } from "zod";

import { store } from "../services/issueStore";
import { notifyAssignee } from "../services/notifier";

const NewIssue = z.object({
  title: z.string().min(3).max(120),
  assignee: z.string().email().optional(),
});

const Move = z.object({ status: z.enum(["open", "in_progress", "closed"]) });

export const issuesRouter = Router();

issuesRouter.get("/", (req, res) => {
  const status = Move.shape.status.optional().safeParse(req.query.status);
  if (!status.success) return res.status(400).json({ error: "unknown_status" });
  return res.json(store.list(status.data));
});

issuesRouter.post("/", (req, res) => {
  const body = NewIssue.safeParse(req.body);
  if (!body.success) return res.status(422).json({ error: "invalid_issue" });
  const issue = store.create(body.data.title, body.data.assignee);
  notifyAssignee(issue);
  return res.status(201).json(issue);
});

issuesRouter.patch("/:id/status", (req, res) => {
  const body = Move.safeParse(req.body);
  if (!body.success) return res.status(422).json({ error: "invalid_status" });
  try {
    return res.json(store.move(Number(req.params.id), body.data.status));
  } catch (error) {
    const reason = (error as Error).message;
    return res.status(reason === "not_found" ? 404 : 409).json({ error: reason });
  }
});

issuesRouter.delete("/:id", (req, res) => {
  const removed = store.remove(Number(req.params.id));
  return res.status(removed ? 204 : 404).end();
});
