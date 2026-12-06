import { ChartLine, FileText, House, Sparkles, SunMedium } from "lucide-react";

export const navigation = [
  { to: "/", label: "Home", short: "Home", icon: House, end: true },
  { to: "/records", label: "Health Records", short: "Records", icon: FileText },
  { to: "/today", label: "Today", short: "Today", icon: SunMedium },
  { to: "/coach", label: "AI Health Coach", short: "Coach", icon: Sparkles },
  { to: "/insights", label: "Insights", short: "Insights", icon: ChartLine },
];

const aliases = {
  "/": "Home",
  "/records": "Health Records",
  "/reports": "Health Records",
  "/today": "Today",
  "/nutrition": "Today",
  "/hydration": "Today",
  "/check-in": "Today",
  "/coach": "AI Health Coach",
  "/recommendations": "AI Health Coach",
  "/assistant": "AI Health Coach",
  "/insights": "Insights",
  "/trends": "Insights",
  "/profile": "Profile",
  "/devices": "Profile",
};

export function titleForPath(pathname) {
  return aliases[pathname] || null;
}
