import { useEffect, useState, useRef, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import * as Dialog from "@radix-ui/react-dialog";
import {
  ScanLine,
  Menu,
  ArrowUp,
  Camera,
  Upload as UploadIcon,
  ScanBarcode,
  History,
  Moon,
  Sun,
  Plus,
  Download,
  ChevronDown,
  Expand,
  ImagePlus,
  Trash2,
  X,
  Info,
  FileText,
  Table2,
  Check,
  Pencil,
  Salad,
  ChevronRight,
  Leaf,
  LayoutDashboard,
} from "lucide-react";
import { Button } from "./components/ui/button";
import {
  api,
  setScanAccess,
  display as fmt,
  unit,
  title,
  download,
  type Meal,
  type Food,
} from "./api";
import Upload from "./Upload";
import { lazy, Suspense } from "react";
const Chart = lazy(() => import("./Chart"));
import "@fontsource-variable/dm-sans";
import "./style.css";
import "./widgets.css";
import "@fontsource-variable/fraunces/full.css";
import "./picnic.css";
import "./interface.css";

function Modal({
  heading,
  close,
  children,
}: {
  heading: string;
  close: () => void;
  children: ReactNode;
}) {
  return (
    <Dialog.Root open onOpenChange={(v) => !v && close()}>
      <Dialog.Portal>
        <Dialog.Overlay className="shade" />
        <Dialog.Content aria-describedby={undefined} className="modal">
          <div className="between mb-5">
            <Dialog.Title>{heading}</Dialog.Title>
            <Dialog.Close aria-label="Close">
              <X />
            </Dialog.Close>
          </div>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
function Nutrients({ meal }: { meal: Meal }) {
  const [idx, select] = useState(-1);
  const [all, expand] = useState(false);
  const v = meal.items[idx]?.values ?? meal.values;
  return (
    <section className="panel nutrients">
      <div className="between">
        <h2>Nutrient breakdown</h2>
        <select
          aria-label="Show nutrients for"
          value={idx}
          onChange={(e) => select(+e.target.value)}
        >
          <option value="-1">Whole meal</option>
          {meal.items.map((i, j) => (
            <option key={j} value={j}>
              {i.name}
            </option>
          ))}
        </select>
      </div>
      <table>
        <thead>
          <tr>
            <th>Nutrient</th>
            <th>Estimated amount</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(v).map(([k, n], i) => (
            <tr key={k} className={!all && i >= 7 ? "extra" : ""}>
              <td>{title(k)}</td>
              <td>
                {fmt(n, k === "calories" ? 0 : 2)} {n != null && unit(k)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <button
        className="link w-full justify-center pt-4"
        onClick={() => expand(!all)}
      >
        {all ? "Show less" : "View all nutrients"}
        <ChevronDown className={all ? "rotate-180" : ""} />
      </button>
    </section>
  );
}
function Rays() {
  return (
    <svg
      className="rays"
      aria-hidden="true"
      viewBox="0 0 50 56"
      fill="currentColor"
    >
      <path d="M46 20Q30 -6 24 3Q20 9 46 20M40 29Q-1 17 3 28Q5 35 40 29M45 38Q10 45 20 54Q24 57 45 38" />
    </svg>
  );
}
function Details({ item: i }: { item: Food }) {
  return (
    <div className="details">
      <p>
        <b>Likely ingredients</b> {i.ingredients.join(", ") || "Unknown"}
      </p>
      <p>
        <b>Preparation</b> {i.preparation}
      </p>
      <p>
        <b>Portion range</b> {fmt(i.low)}–{fmt(i.high)} g
      </p>
      <p>{i.assumptions}</p>
      <p>
        <b>Source</b> {i.source}
      </p>
    </div>
  );
}
function App() {
  const [menu, setMenu] = useState(false);
  const [foods, setFoods] = useState<string[]>([]);
  const [message, notify] = useState("");
  useEffect(() => {
    if (!message) return;
    const timer = setTimeout(() => notify(""), 3400);
    return () => clearTimeout(timer);
  }, [message]);
  const [mode, chooseMode] = useState<"label" | "meal">("meal");
  const camera = useRef<HTMLInputElement>(null);
  const [protectedScans, protect] = useState(false);
  const [unlocked, unlock] = useState(false);
  const [scanConfigured, scanConfig] = useState(true);
  const pendingScan = useRef(false);
  const start = (kind: "meal" | "label", file?: File) => {
    setMenu(false);
    drop(file);
    chooseMode(kind);
    if (protectedScans && !unlocked) {
      pendingScan.current = true;
      open("access");
      return;
    }
    show(true);
  };
  const [dropped, drop] = useState<File>();
  const [meal, set] = useState<Meal>(),
    [history, list] = useState<Meal[]>(),
    [photo, preview] = useState(""),
    [upload, show] = useState(false),
    [busy, wait] = useState(false),
    [error, fail] = useState(""),
    [modal, open] = useState(""),
    [index, edit] = useState(0),
    [dark, toggle] = useState(localStorage.theme === "dark");
  const load = () => {
    fail("");
    api("sample")
      .then(set)
      .catch((e) => fail(e.message));
  };
  useEffect(load, []);
  useEffect(() => {
    document.title =
      (history
        ? "Meal history"
        : meal && !meal.sample
          ? "Meal analysis"
          : "Meal scanner & nutrition estimates") + " | NutriScanX";
    const description = document.querySelector('meta[name="description"]');
    description?.setAttribute(
      "content",
      history
        ? "Revisit saved meals, inspect nutrition estimates and manage your NutriScanX history."
        : "Scan a meal or label, check ingredients and adjust portions for estimated calories, macros and micronutrients.",
    );
  }, [history, meal]);
  function home() {
    close();
    setMenu(false);
    list(undefined);
    window.scrollTo({ top: 0 });
  }
  function openHistory() {
    setMenu(false);
    run(async () => {
      list(await api<Meal[]>("history"));
      window.scrollTo({ top: 0 });
    });
  }
  function lockAction() {
    setMenu(false);
    if (unlocked) {
      setScanAccess("");
      unlock(false);
      notify("Scans locked.");
    } else {
      pendingScan.current = false;
      open("access");
    }
  }
  useEffect(() => {
    api<{ protected_scans: boolean; scan_configured: boolean }>("config")
      .then((c) => {
        protect(c.protected_scans);
        scanConfig(c.scan_configured);
      })
      .catch(() => {});
  }, []);
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.theme = dark ? "dark" : "light";
  }, [dark]);
  useEffect(
    () => () => {
      if (photo) URL.revokeObjectURL(photo);
    },
    [photo],
  );
  function close() {
    open("");
    fail("");
  }
  function food(j: number) {
    if (!foods.length)
      api<string[]>("foods")
        .then(setFoods)
        .catch(() => fail("Food suggestions could not load. Try again."));
    edit(j);
    open("food");
  }
  async function run(action: () => Promise<void>) {
    wait(true);
    notify("");
    fail("");
    try {
      await action();
    } catch (e) {
      fail(
        e instanceof TypeError
          ? "Connection lost. Check your network and try again."
          : (e as Error).message,
      );
    } finally {
      wait(false);
    }
  }
  function patch(index: number, changes: object) {
    return run(async () => {
      set(await api("meals/" + meal!.id, "PATCH", { index, ...changes }));
      close();
      notify("Meal saved. Nutrition estimates updated.");
    });
  }
  async function analyze(file: File, mode: string) {
    const data = new FormData();
    data.append("file", file);
    data.append("mode", mode);
    const result = await api("analyze", "POST", data);
    set(result);
    preview(URL.createObjectURL(file));
    list(undefined);
    show(false);
    close();
    notify("Analysis saved to your history.");
    window.scrollTo({ top: 0 });
  }
  const i = meal?.items[index];
  const src = meal?.sample ? "/picnic.png" : photo;
  const landing = meal?.sample && !history;
  const warning = error && (
    <div role="alert" className="warning">
      {error}{" "}
      {!meal ? (
        <button onClick={load}>Retry</button>
      ) : (
        <button aria-label="Dismiss error" onClick={() => fail("")}>
          Dismiss
        </button>
      )}
    </div>
  );
  return (
    <>
      <div id="top" className={landing ? "picnic" : ""}>
        <header>
          <nav aria-label="Main">
            <a href="/" className="brand" aria-label="NutriScanX home">
              <span>
                <ScanLine />
                <Leaf />
              </span>
              NutriScanX
            </a>
            <div className="links">
              <button className={!history ? "active" : ""} onClick={home}>
                <LayoutDashboard />
                Dashboard
              </button>
              <button className={history ? "active" : ""} onClick={openHistory}>
                <History />
                History
              </button>
            </div>
            <div className="actions">
              {protectedScans && (
                <Button variant="outline" onClick={lockAction}>
                  {unlocked ? "Lock scans" : "Unlock scans"}
                </Button>
              )}
              <button
                aria-label="Toggle dark mode"
                onClick={() => toggle(!dark)}
              >
                {dark ? <Sun /> : <Moon />}
              </button>
              {landing ? (
                <Button onClick={() => open("export")}>
                  <Download />
                  Export<span>report</span>
                </Button>
              ) : (
                <Button onClick={() => start("meal")}>
                  <Plus />
                  New scan
                </Button>
              )}
              <button
                className="mobileMenu"
                aria-label="Open navigation"
                aria-expanded={menu}
                aria-haspopup="dialog"
                onClick={() => setMenu(true)}
              >
                <Menu />
              </button>
            </div>
          </nav>
        </header>
        {menu && (
          <Modal heading="Menu" close={() => setMenu(false)}>
            <div className="menuItems">
              <button onClick={home}>
                <LayoutDashboard />
                Dashboard
              </button>
              <button onClick={openHistory}>
                <History />
                Meal history
              </button>
              <button onClick={() => start("meal")}>
                <ImagePlus />
                New scan
              </button>
              <button onClick={() => start("label")}>
                <ScanBarcode />
                Scan nutrition label
              </button>
              {meal && !history && (
                <button
                  onClick={() => {
                    setMenu(false);
                    open("export");
                  }}
                >
                  <Download />
                  Export report
                </button>
              )}
              {protectedScans && (
                <button onClick={lockAction}>
                  {unlocked ? "Lock scans" : "Unlock scans"}
                </button>
              )}
            </div>
          </Modal>
        )}
        <main aria-busy={busy}>
          {!modal && warning}
          {history ? (
            <>
              <h1>Meal history</h1>
              <p className="my-4">
                Recent analyses on this browser. Photos are discarded after
                analysis.
              </p>
              {!history.length && (
                <section className="panel empty">
                  <Salad />
                  <h2>No saved meals yet</h2>
                  <p>
                    Scan a meal or edit the sample to save your first analysis.
                  </p>
                  <Button onClick={() => start("meal")}>Scan a meal</Button>
                </section>
              )}
              {history.map((m) => (
                <section className="panel between mb-3" key={m.id}>
                  <button
                    className="text-left"
                    onClick={() => {
                      set(m);
                      preview("");
                      list(undefined);
                      window.scrollTo({ top: 0 });
                    }}
                  >
                    <b>
                      {m.sample ? "Sample · " : ""}
                      {m.items.map((f) => f.name).join(", ")}
                    </b>
                    <p>
                      {new Date(m.created).toLocaleString()} · ~
                      {fmt(m.values.calories, 0)} kcal
                    </p>
                  </button>
                  <button
                    aria-label="Delete meal"
                    onClick={() => {
                      if (confirm("Delete this meal permanently?"))
                        run(async () => {
                          await api("meals/" + m.id, "DELETE");
                          list(history.filter((h) => h !== m));
                          if (m.id === meal?.id) load();
                          notify("Meal deleted.");
                        });
                    }}
                  >
                    <Trash2 />
                  </button>
                </section>
              ))}
            </>
          ) : meal ? (
            <>
              {meal.sample ? (
                <div className="welcome">
                  <h1>
                    <Rays />
                    <span>What’s on your plate?</span>
                    <Rays />
                  </h1>
                  <p>Snap a photo. Get your nutrition estimate.</p>
                </div>
              ) : (
                <div className="between intro">
                  <div>
                    <h1>Meal analysis</h1>
                    <p>
                      Review your food items and adjust portions for a better
                      estimate.
                    </p>
                  </div>
                  <Button variant="outline" onClick={() => open("export")}>
                    <Download />
                    Export<span>report</span>
                    <ChevronDown />
                  </Button>
                </div>
              )}
              <div className="gridLayout">
                <section
                  className="photo"
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={(e) => {
                    e.preventDefault();
                    const file = e.dataTransfer.files[0];
                    if (file) {
                      start("meal", file);
                    }
                  }}
                >
                  {src ? (
                    <>
                      <picture className="contents">
                        {meal.sample && (
                          <source
                            media="(max-width: 600px)"
                            srcSet="/meal.png"
                          />
                        )}
                        <img
                          src={src}
                          alt={meal.items.map((f) => f.name).join(", ")}
                        />
                      </picture>
                      {!meal.sample && (
                        <button
                          className="expand"
                          aria-label="Enlarge meal photo"
                          onClick={() => open("photo")}
                        >
                          <Expand />
                        </button>
                      )}
                      {meal.sample && (
                        <>
                          <span className="sample">Sample meal</span>
                          <input
                            hidden
                            ref={camera}
                            type="file"
                            accept="image/jpeg,image/webp,image/png"
                            capture="environment"
                            onChange={(e) => {
                              const file = e.target.files?.[0];
                              if (file) start("meal", file);
                              e.target.value = "";
                            }}
                          />
                          <div className="heroActions">
                            <button onClick={() => start("meal")}>
                              <UploadIcon />
                              Upload photo
                            </button>
                            <button onClick={() => camera.current?.click()}>
                              <Camera />
                              Take photo
                            </button>
                            <button onClick={() => start("label")}>
                              <ScanBarcode />
                              Scan label
                            </button>
                          </div>
                        </>
                      )}
                    </>
                  ) : (
                    <Salad size={64} />
                  )}
                  {!meal.sample && (
                    <button className="replace" onClick={() => start("meal")}>
                      <ImagePlus />
                      {src ? "Change photo" : "Upload new photo"}
                    </button>
                  )}
                </section>
                <section className="panel summary" id="nutrition">
                  <div className="between">
                    <h2>Nutrition summary</h2>
                    <button
                      className="estimate"
                      onClick={() => open("estimate")}
                    >
                      <Info />
                      Estimated
                    </button>
                  </div>
                  <Suspense fallback={<p>Loading chart…</p>}>
                    <Chart values={meal.values} />
                  </Suspense>
                  <div className="stats">
                    {["fibre", "sugar", "sodium"].map((k) => (
                      <div key={k}>
                        <p>{title(k)}</p>
                        <strong>{fmt(meal.values[k])}</strong>{" "}
                        {meal.values[k] != null && unit(k)}
                      </div>
                    ))}
                  </div>
                </section>
                <section className="panel foods">
                  <div className="between">
                    <h2>
                      Identified foods <small>{meal.items.length}</small>
                    </h2>
                    <button
                      className="link"
                      onClick={() => food(meal.items.length)}
                    >
                      <Plus />
                      Add food
                    </button>
                  </div>
                  {meal.items.map((f, j) => (
                    <div className="food" key={j + f.name + f.grams}>
                      <button className="foodname" onClick={() => food(j)}>
                        <span>{j + 1}</span>
                        <div>
                          {f.name}
                          {f.clarify && (
                            <p className="question">Confirm details</p>
                          )}
                        </div>
                      </button>
                      <label>
                        <input
                          type="number"
                          aria-label={f.name + " grams"}
                          disabled={busy}
                          min=".1"
                          max="10000"
                          step="any"
                          defaultValue={+f.grams.toFixed(2)}
                          onKeyDown={(e) => {
                            if (e.key === "Enter") e.currentTarget.blur();
                          }}
                          onBlur={(e) => {
                            const t = e.target;
                            if (!t.value || !t.validity.valid) {
                              fail(
                                "Enter a serving between 0.1 and 10,000 grams.",
                              );
                              t.value = String(f.grams);
                            } else if (+t.value !== f.grams) {
                              const grams = +t.value;
                              t.value = String(f.grams);
                              patch(j, { grams });
                            }
                          }}
                        />
                        g
                      </label>
                      <span>
                        {fmt(f.values.calories, 0)}{" "}
                        {f.values.calories != null && "kcal"}
                      </span>
                      <button
                        aria-label={"Edit " + f.name}
                        onClick={() => food(j)}
                      >
                        <Pencil />
                      </button>
                      <div className="print">
                        <Details item={f} />
                      </div>
                    </div>
                  ))}
                  <p className="foot">
                    Select a food to review ingredients, assumptions and
                    sources.
                  </p>
                  {meal.items.some((f) =>
                    f.source.startsWith("AI estimate"),
                  ) && (
                    <p className="warning">
                      AI nutrient estimates used for{" "}
                      {meal.items
                        .filter((f) => f.source.startsWith("AI estimate"))
                        .map((f) => f.name)
                        .join(", ")}
                      . No matching reference was available.
                    </p>
                  )}
                </section>
                <Nutrients
                  key={JSON.stringify(meal.items.map((f) => f.name))}
                  meal={meal}
                />
              </div>
              <section className="print">
                <h2>Estimated nutrients by food</h2>
                {Array.from(
                  { length: Math.ceil(meal.items.length / 4) },
                  (_, page) => meal.items.slice(page * 4, page * 4 + 4),
                ).map((batch, n) => (
                  <table key={n}>
                    <thead>
                      <tr>
                        <th>Nutrient</th>
                        {batch.map((item, j) => (
                          <th key={j}>{item.name}</th>
                        ))}
                        <th>Whole meal</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.keys(meal.values).map((k) => (
                        <tr key={k}>
                          <td>
                            {title(k)} ({unit(k)})
                          </td>
                          {batch.map((f, j) => (
                            <td key={j}>{fmt(f.values[k], 2)}</td>
                          ))}
                          <td>{fmt(meal.values[k], 2)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ))}
              </section>
              <aside>
                <Info />
                Values are estimates. Cooking oil, sauces, hidden ingredients
                and serving sizes can change the result.{" "}
                {meal.sample && "This sample uses illustrative data."}
              </aside>
            </>
          ) : (
            !error && <p role="status">Loading meal…</p>
          )}
        </main>
        <footer>
          <a href="/" className="footerLogo">
            NutriScanX
          </a>
          {meal && !history && (
            <button onClick={() => open("estimate")}>
              <Info />
              How estimates work
            </button>
          )}
          <a href="#top">
            Back to top <ArrowUp />
          </a>
        </footer>
        {message && !busy && (
          <div className="confirmation" role="status">
            <Check />
            {message}
          </div>
        )}
        {busy && (
          <div className="progress" role="status">
            Updating…
          </div>
        )}
      </div>
      <Upload
        initialMode={mode}
        initialFile={dropped}
        open={upload}
        onOpenChange={(v) => {
          if (!v) drop(undefined);
          show(v);
        }}
        onAnalyze={analyze}
      />
      {modal && meal && (
        <Modal
          heading={
            (
              {
                export: "Export report",
                photo: "Meal photo",
                food: i ? "Review food" : "Add food",
                estimate: "About this estimate",
                access: "Unlock real scans",
              } as Record<string, string>
            )[modal]
          }
          close={close}
        >
          {warning}
          {modal === "photo" && <img src={src} alt="Meal preview" />}
          {modal === "access" && (
            <form
              onSubmit={(event) => {
                event.preventDefault();
                const data = new FormData(event.currentTarget);
                const code = String(data.get("code") || "");
                run(async () => {
                  setScanAccess(code);
                  try {
                    await api("scan-access");
                  } catch (error) {
                    setScanAccess("");
                    unlock(false);
                    throw error;
                  }
                  unlock(true);
                  notify("Scans unlocked.");
                  close();
                  if (pendingScan.current) {
                    pendingScan.current = false;
                    show(true);
                  }
                });
              }}
            >
              <p>
                {scanConfigured
                  ? "Use your private scan code to analyze a photo. Never enter a provider API key."
                  : "Photo scans are unavailable. You can still explore the sample meal."}
              </p>
              <label>
                Scan access code
                <input
                  name="code"
                  type="password"
                  autoComplete="off"
                  required
                  maxLength={256}
                  disabled={!scanConfigured}
                />
              </label>
              <Button disabled={busy || !scanConfigured}>Unlock</Button>
            </form>
          )}
          {modal === "export" && (
            <div className="grid gap-3">
              <Button
                onClick={() => {
                  close();
                  setTimeout(() => window.print(), 150);
                }}
              >
                <FileText />
                Print or save as PDF
              </Button>
              <Button
                variant="outline"
                onClick={() => {
                  download(meal);
                  close();
                  notify("CSV download started.");
                }}
              >
                <Table2 />
                Download CSV
              </Button>
            </div>
          )}
          {modal === "estimate" && (
            <>
              <p>
                Estimated energy range {fmt(meal.low.calories, 0)}–
                {fmt(meal.high.calories, 0)} kcal, based on portion ranges
                alone. Missing values make the corresponding meal total unknown.
                Check database matches and label readings before relying on
                them.
              </p>
              {meal.items.map((f, j) => (
                <button
                  className="between w-full py-3"
                  key={j}
                  onClick={() => food(j)}
                >
                  {f.name} <ChevronRight />
                </button>
              ))}
            </>
          )}
          {modal === "food" && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const d = new FormData(e.currentTarget);
                const name = String(d.get("name")).trim();
                if (!name) {
                  fail("Enter a food name.");
                  return;
                }
                if (name)
                  patch(index, {
                    name,
                    grams: Number(d.get("grams")),
                    confirm: true,
                  });
              }}
            >
              <label>
                Food name
                <input
                  name="name"
                  list="food-choices"
                  pattern=".*\S.*"
                  required
                  maxLength={120}
                  defaultValue={i?.name}
                />
                <datalist id="food-choices">
                  {foods.map((name) => (
                    <option key={name} value={name} />
                  ))}
                </datalist>
              </label>
              <label>
                Serving size (g)
                <input
                  name="grams"
                  type="number"
                  step="any"
                  min=".1"
                  max="10000"
                  required
                  defaultValue={i?.grams ?? 100}
                />
              </label>
              {i && <Details item={i} />}
              {i?.clarify && (
                <p className="question">
                  {i.clarify} Confirm below or update the food name with
                  corrections.
                </p>
              )}
              <div className="between mt-5">
                {i && meal.items.length > 1 && (
                  <Button
                    type="button"
                    variant="ghost"
                    disabled={busy}
                    onClick={() => patch(index, { remove: true })}
                  >
                    <Trash2 />
                    Remove
                  </Button>
                )}
                <Button disabled={busy}>
                  <Check />
                  {i ? "Confirm changes" : "Add food"}
                </Button>
              </div>
            </form>
          )}
        </Modal>
      )}
    </>
  );
}
if (!["/", "/index.html"].includes(location.pathname))
  location.replace("/404.html");
else createRoot(document.getElementById("root")!).render(<App />);
