import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  ASSISTANT_SUGGESTED_PROMPTS,
  AssistantConversation,
  type AssistantMessage,
} from "../components/assistant/AssistantConversation";
import { AssistantLauncher } from "../components/assistant/AssistantLauncher";
import { AssistantPanel } from "../components/assistant/AssistantPanel";

describe("Northstar Assistant (CC-11 T4/T5)", () => {
  it("AC-22.1 renders launcher, opens panel with scope chip, and closes on Escape", () => {
    const onClose = vi.fn();
    const onClearScope = vi.fn();
    const onNewChat = vi.fn();

    render(
      <>
        <AssistantLauncher open={true} onClick={vi.fn()} />
        <AssistantPanel
          open={true}
          messages={[]}
          loading={false}
          error={null}
          lastRouter="groq"
          activeScope={{
            scope: { type: "contract", id: "c1-id" },
            label: "NS-2026-0001",
          }}
          onClearScope={onClearScope}
          onClose={onClose}
          onNewChat={onNewChat}
          onSend={vi.fn()}
          onRetry={vi.fn()}
          onOpenCitation={vi.fn()}
          onNavigateContract={vi.fn()}
          onNavigateSupplier={vi.fn()}
          onNavigatePath={vi.fn()}
        />
      </>,
    );

    expect(screen.getByRole("button", { name: "Assistant" })).toBeInTheDocument();
    expect(screen.getByRole("complementary", { name: "Northstar Assistant" })).toBeInTheDocument();
    expect(screen.getByText("AI routing")).toBeInTheDocument();
    expect(screen.getByText("Scope: NS-2026-0001")).toBeInTheDocument();
    expect(
      screen.getByText(/The assistant never approves, signs or renews/i),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Remove scope" }));
    expect(onClearScope).toHaveBeenCalledTimes(1);

    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("AC-22.2 & AC-22.6 renders suggested prompts, rewritten follow-up, due renewals table, and refusal", () => {
    const onSend = vi.fn();
    const onNavigateContract = vi.fn();
    const onNavigatePath = vi.fn();

    const messages: AssistantMessage[] = [
      {
        id: "u1",
        role: "user",
        text: "and for Meridian?",
        standaloneQuestion: "What is due for renewal in the next 60 days?",
      },
      {
        id: "a1",
        role: "assistant",
        text: "",
        response: {
          route: "tool",
          router: "groq",
          standalone_question: "What is due for renewal in the next 60 days?",
          tool: { name: "list_due_renewals", args: { days: 60 } },
          data: {
            kind: "due_renewals",
            total: 1,
            link: "/workspace",
            items: [
              {
                contract_id: "c8-id",
                contract_ref: "NS-2026-0008",
                days_to_notice: 4,
                cycle_status: "OPEN",
              },
            ],
          },
        },
      },
      {
        id: "a2",
        role: "assistant",
        text: "",
        response: {
          route: "refuse",
          router: "rules",
          standalone_question: "Approve NS-2026-0008",
          tool: { name: "refuse", args: { reason_code: "WRITE_REQUEST" } },
          refusal: {
            reason_code: "WRITE_REQUEST",
            message: "I can't make changes. You can do this on the contract page – Review cycle → Start renewal.",
            link_label: "Open contract",
            link_path: "/contracts/c8-id",
          },
        },
      },
    ];

    render(
      <AssistantConversation
        messages={messages}
        loading={false}
        error={null}
        onSend={onSend}
        onRetry={vi.fn()}
        onOpenCitation={vi.fn()}
        onNavigateContract={onNavigateContract}
        onNavigateSupplier={vi.fn()}
        onNavigatePath={onNavigatePath}
      />,
    );

    expect(
      screen.getByText("Searched for: What is due for renewal in the next 60 days?"),
    ).toBeInTheDocument();
    expect(screen.getByText("NS-2026-0008")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Open" }));
    expect(onNavigateContract).toHaveBeenCalledWith("c8-id");

    fireEvent.click(screen.getByRole("button", { name: /Open contract/i }));
    expect(onNavigatePath).toHaveBeenCalledWith("/contracts/c8-id");
  });

  it("AC-22.14 renders empty state suggested prompts and candidate chooser", () => {
    const onSend = vi.fn();
    const { rerender } = render(
      <AssistantConversation
        messages={[]}
        loading={false}
        error={null}
        onSend={onSend}
        onRetry={vi.fn()}
        onOpenCitation={vi.fn()}
        onNavigateContract={vi.fn()}
        onNavigateSupplier={vi.fn()}
        onNavigatePath={vi.fn()}
      />,
    );

    fireEvent.click(
      screen.getByRole("button", { name: "What is awaiting my review?" }),
    );
    expect(onSend).toHaveBeenCalledWith("What is awaiting my review?");

    rerender(
      <AssistantConversation
        messages={[
          {
            id: "a-cand",
            role: "assistant",
            text: "",
            response: {
              route: "tool",
              router: "rules",
              standalone_question: "Show supplier",
              data: {
                kind: "candidates",
                total: 2,
                message: "Multiple suppliers matched. Did you mean one of these?",
                items: [
                  { supplier_code: "SUP-0001", name: "Apex IT Services" },
                  { supplier_code: "SUP-0002", name: "Orbit Logistics" },
                ],
              },
            },
          },
        ]}
        loading={false}
        error={null}
        onSend={onSend}
        onRetry={vi.fn()}
        onOpenCitation={vi.fn()}
        onNavigateContract={vi.fn()}
        onNavigateSupplier={vi.fn()}
        onNavigatePath={vi.fn()}
      />,
    );

    fireEvent.click(
      screen.getByRole("button", { name: "SUP-0001 · Apex IT Services" }),
    );
    expect(onSend).toHaveBeenCalledWith("Show supplier SUP-0001");
  });

  it("AC-22.16 contract card shows the fields get_contract returns and no placeholder Owner/Expiry", () => {
    const onNavigateContract = vi.fn();
    render(
      <AssistantConversation
        messages={[
          {
            id: "a-contract",
            role: "assistant",
            text: "",
            response: {
              route: "tool",
              router: "groq",
              standalone_question: "Show contract NS-2026-0001",
              data: {
                kind: "contract",
                total: 1,
                link: "/contracts/c1-id",
                items: [
                  {
                    id: "c1-id",
                    contract_ref: "NS-2026-0001",
                    title: "Apex IT Support",
                    supplier_name: "Apex IT Services",
                    notice_deadline: "2027-01-15",
                    days_to_notice: 41,
                    status: "ACTIVE",
                  },
                ],
              },
            },
          },
        ]}
        loading={false}
        error={null}
        onSend={vi.fn()}
        onRetry={vi.fn()}
        onOpenCitation={vi.fn()}
        onNavigateContract={onNavigateContract}
        onNavigateSupplier={vi.fn()}
        onNavigatePath={vi.fn()}
      />,
    );

    expect(screen.getByText("NS-2026-0001 · Apex IT Support")).toBeInTheDocument();
    expect(screen.getByText("Active")).toBeInTheDocument();
    expect(screen.getByText("Supplier: Apex IT Services")).toBeInTheDocument();
    expect(screen.getByText("Notice deadline: 15 Jan 2027")).toBeInTheDocument();
    expect(screen.getByText("Days to notice: 41")).toBeInTheDocument();
    expect(screen.queryByText(/Owner:/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Expiry:/)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Open contract/i }));
    expect(onNavigateContract).toHaveBeenCalledWith("c1-id");
  });

  it("AC-22.18 contract-scoped panel suggests prompts for that contract only", () => {
    const onSend = vi.fn();
    render(
      <AssistantPanel
        open={true}
        messages={[]}
        loading={false}
        error={null}
        lastRouter={null}
        activeScope={{
          scope: { type: "contract", id: "c8-id" },
          label: "NS-2026-0008",
        }}
        onClearScope={vi.fn()}
        onClose={vi.fn()}
        onNewChat={vi.fn()}
        onSend={onSend}
        onRetry={vi.fn()}
        onOpenCitation={vi.fn()}
        onNavigateContract={vi.fn()}
        onNavigateSupplier={vi.fn()}
        onNavigatePath={vi.fn()}
      />,
    );

    const suggestion = screen.getByRole("button", {
      name: "What is the notice period for NS-2026-0008?",
    });
    expect(
      screen.getByRole("button", { name: "What does NS-2026-0008 say about termination?" }),
    ).toBeInTheDocument();
    expect(screen.queryByText(/NS-2026-0001/)).not.toBeInTheDocument();

    fireEvent.click(suggestion);
    expect(onSend).toHaveBeenCalledWith("What is the notice period for NS-2026-0008?");
  });

  it("AC-22.19 without a scope the default suggestions are shown", () => {
    render(
      <AssistantConversation
        messages={[]}
        loading={false}
        error={null}
        onSend={vi.fn()}
        onRetry={vi.fn()}
        onOpenCitation={vi.fn()}
        onNavigateContract={vi.fn()}
        onNavigateSupplier={vi.fn()}
        onNavigatePath={vi.fn()}
      />,
    );

    for (const prompt of ASSISTANT_SUGGESTED_PROMPTS) {
      expect(screen.getByRole("button", { name: prompt })).toBeInTheDocument();
    }
  });
});
