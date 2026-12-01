import express from "express";

import { logger } from "./lib/logger";
import { requestId } from "./lib/requestId";
import { commentsRouter } from "./routes/comments";
import { issuesRouter } from "./routes/issues";

const app = express();
app.use(express.json({ limit: "64kb" }));
app.use(requestId);
app.use("/api/issues", issuesRouter);
app.use("/api/issues", commentsRouter);

const port = Number(process.env.PORT ?? 4000);
app.listen(port, () => logger.info({ port }, "tracker listening"));
