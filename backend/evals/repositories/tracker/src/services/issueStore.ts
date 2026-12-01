export type Status = "open" | "in_progress" | "closed";

export interface Issue {
  id: number;
  title: string;
  status: Status;
  assignee?: string;
  updatedAt: Date;
}

const ALLOWED: Record<Status, Status[]> = {
  open: ["in_progress", "closed"],
  in_progress: ["open", "closed"],
  closed: ["open"],
};

export class IssueStore {
  private issues = new Map<number, Issue>();
  private nextId = 1;

  create(title: string, assignee?: string): Issue {
    const issue: Issue = {
      id: this.nextId++,
      title,
      assignee,
      status: "open",
      updatedAt: new Date(),
    };
    this.issues.set(issue.id, issue);
    return issue;
  }

  list(status?: Status): Issue[] {
    const all = [...this.issues.values()];
    return status ? all.filter((issue) => issue.status === status) : all;
  }

  get(id: number): Issue | undefined {
    return this.issues.get(id);
  }

  move(id: number, status: Status): Issue {
    const issue = this.issues.get(id);
    if (!issue) throw new Error("not_found");
    if (!ALLOWED[issue.status].includes(status)) throw new Error("bad_transition");
    issue.status = status;
    issue.updatedAt = new Date();
    return issue;
  }

  remove(id: number): boolean {
    return this.issues.delete(id);
  }
}

export const store = new IssueStore();
