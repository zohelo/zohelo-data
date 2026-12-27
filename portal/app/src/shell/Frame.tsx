/**
 * Provides the application frame with navigation and page routing.
 */
import { JSX } from "react";
import { Link, Navigate, Route, Routes, useLocation } from "react-router";
import { pages, mainPlaces, Page } from "./pages";

export default function Frame(): JSX.Element {
  const location = useLocation();

  const hasRootPage = pages.some((p: Page): boolean => p.address === "/");
  if (!hasRootPage && location.pathname === "/") {
    const firstPage = pages[0];
    if (firstPage) {
      return <Navigate to={firstPage.address} replace />;
    }
  }

  const menuPages = pages.filter((p: Page): boolean => p.menu !== undefined);

  return (
    <div className="flex flex-col h-full w-full">
      <nav aria-label="Pages" className="flex gap-4 p-2 bg-secondary border-b">
        {menuPages.map((p: Page): JSX.Element => {
          const isActive = location.pathname === p.address;
          return (
            <Link
              key={p.address}
              to={p.address}
              aria-current={isActive ? "page" : undefined}
              className={isActive ? "font-bold underline" : ""}
            >
              {p.name}
            </Link>
          );
        })}
      </nav>
      <div className="flex-1 flex flex-col overflow-hidden">
        <Routes>
          {pages.map((p: Page): JSX.Element => (
            <Route
              key={p.address}
              path={p.address}
              element={
                <main className="flex-1 overflow-auto flex flex-col">
                  <p.Component />
                </main>
              }
            />
          ))}
          <Route
            path="*"
            element={
              <main className="flex-1 overflow-auto flex flex-col p-6">
                <p>There is no page {location.pathname}.</p>
                <div className="flex gap-4 mt-4">
                  {mainPlaces.map((mp: Page): JSX.Element => (
                    <Link key={mp.address} to={mp.address} className="underline">
                      {mp.name}
                    </Link>
                  ))}
                </div>
              </main>
            }
          />
        </Routes>
      </div>
    </div>
  );
}
