/* Shared UI components for HackFusion frontend. */

export function StatusBadge({ status }: { status: string }) {
  const colors: Record<string, string> = {
    SUBMITTED: "bg-yellow-100 text-yellow-800",
    IN_REVIEW: "bg-blue-100 text-blue-800",
    ASSIGNED: "bg-indigo-100 text-indigo-800",
    IN_PROGRESS: "bg-purple-100 text-purple-800",
    RESOLVED: "bg-green-100 text-green-800",
    CLOSED: "bg-gray-100 text-gray-800",
    REOPENED: "bg-red-100 text-red-800",
  };
  return (
    <span className={`px-2 py-1 rounded text-xs font-medium ${colors[status] || "bg-gray-100 text-gray-800"}`}>
      {status}
    </span>
  );
}

export function PriorityBadge({ priority }: { priority: string }) {
  const colors: Record<string, string> = {
    CRITICAL: "bg-red-100 text-red-800",
    HIGH: "bg-orange-100 text-orange-800",
    MEDIUM: "bg-yellow-100 text-yellow-800",
    LOW: "bg-green-100 text-green-800",
  };
  return (
    <span className={`px-2 py-1 rounded text-xs font-medium ${colors[priority] || "bg-gray-100 text-gray-800"}`}>
      {priority}
    </span>
  );
}

export function SlaRiskBadge({ risk }: { risk: string }) {
  const colors: Record<string, string> = {
    BREACHED: "bg-red-100 text-red-800",
    AT_RISK: "bg-orange-100 text-orange-800",
    LOW: "bg-green-100 text-green-800",
  };
  return (
    <span className={`px-2 py-1 rounded text-xs font-medium ${colors[risk] || "bg-gray-100 text-gray-800"}`}>
      {risk}
    </span>
  );
}
