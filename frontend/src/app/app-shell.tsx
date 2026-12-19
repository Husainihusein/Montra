import { Activity } from "lucide-react"
import { NavLink, Outlet } from "react-router"

import { ThemeToggle } from "@/components/theme/theme-toggle"
import { cn } from "@/lib/utils"

const NAV_ITEMS = [
  // "end" so Dashboard is only active on "/" itself, not on every page.
  { to: "/", label: "Dashboard", end: true },
  { to: "/investigations", label: "Investigations", end: false },
  { to: "/learn", label: "Learn", end: false },
] as const

/** Shared frame for every page: brand, navigation and theme. Page-specific controls (such as
 * the dashboard's time range and refresh) belong to the page, not here. */
export function AppShell() {
  return (
    <div className="min-h-svh">
      <header className="sticky top-0 z-10 border-b bg-background/90 backdrop-blur-sm">
        <div className="mx-auto flex h-12 max-w-[1600px] items-center gap-3 px-4 sm:gap-6 sm:px-6">
          <NavLink to="/" className="flex items-center gap-2 rounded-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none">
            <Activity aria-hidden className="size-4 text-chart-1" />
            <span className="text-sm font-semibold tracking-tight">Montra</span>
          </NavLink>

          <nav aria-label="Main" className="flex min-w-0 items-center gap-0.5 sm:gap-1">
            {NAV_ITEMS.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  cn(
                    "rounded-md px-2 py-1 text-xs font-medium whitespace-nowrap transition-colors sm:text-sm",
                    "focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none",
                    isActive ? "bg-muted text-foreground" : "text-muted-foreground hover:text-foreground",
                  )
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>

          <div className="ml-auto">
            <ThemeToggle />
          </div>
        </div>
      </header>
      <Outlet />
    </div>
  )
}
