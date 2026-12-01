import { Router } from "express";

import { store } from "../services/issueStore";

interface Comment {
  author: string;
  text: string;
}

const MAX_COMMENT_LENGTH = 2000;
const comments = new Map<number, Comment[]>();

export const commentsRouter = Router();

commentsRouter.get("/:id/comments", (req, res) => {
  res.json(comments.get(Number(req.params.id)) ?? []);
});

commentsRouter.post("/:id/comments", (req, res) => {
  const id = Number(req.params.id);
  if (!store.get(id)) return res.status(404).json({ error: "not_found" });
  const { author, text } = req.body as Comment;
  if (!author || !text || text.length > MAX_COMMENT_LENGTH) {
    return res.status(422).json({ error: "invalid_comment" });
  }
  comments.set(id, [...(comments.get(id) ?? []), { author, text }]);
  return res.status(201).json({ author, text });
});
