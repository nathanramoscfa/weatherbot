// frontend/docs-capture/capture.spec.ts
import { writeFileSync } from "node:fs";
import { expect, test, type Locator, type Page } from "@playwright/test";

type CaptureName = "dashboard" | "dashboard-dark" | "map" | "replay" | "storms" | "settings";
const screenshotOptions = { animations: "disabled", caret: "hide", scale: "css" } as const;

async function expectBasemap(map: Locator): Promise<void> {
  await expect.poll(
    () => map.evaluate((element) => {
      const bounds = element.getBoundingClientRect();
      const visibleTiles = Array.from(
        element.querySelectorAll<HTMLImageElement>("img.leaflet-tile"),
      ).filter((tile) => {
        const rectangle = tile.getBoundingClientRect();
        return rectangle.left < bounds.right && rectangle.right > bounds.left
          && rectangle.top < bounds.bottom && rectangle.bottom > bounds.top;
      });
      return visibleTiles.length > 0 && visibleTiles.every((tile) =>
        tile.src.startsWith("https://tile.openstreetmap.org/")
        && tile.classList.contains("leaflet-tile-loaded")
        && tile.naturalWidth === 256
        && getComputedStyle(tile).opacity === "1",
      );
    }),
    { message: "OpenStreetMap tiles must load before the screenshot", timeout: 30_000 },
  ).toBe(true);
}

async function maxBlankQuarterShare(map: Locator, png: Uint8Array): Promise<number> {
  return map.evaluate(async (element, bytes) => {
    const bitmap = await createImageBitmap(new Blob([Uint8Array.from(bytes)], { type: "image/png" }));
    const { x, y, width, height } = element.getBoundingClientRect();
    const inset = 4;
    const canvas = document.createElement("canvas");
    canvas.width = Math.floor(width) - 2 * inset;
    canvas.height = Math.floor(height) - 2 * inset;
    const context = canvas.getContext("2d");
    if (!context) {
      throw new Error("Cannot inspect the screenshot without a 2D canvas");
    }
    context.fillStyle = getComputedStyle(element).backgroundColor;
    context.fillRect(0, 0, 1, 1);
    const [red, green, blue] = context.getImageData(0, 0, 1, 1).data;
    context.drawImage(bitmap, -Math.round(x) - inset, -Math.round(y) - inset);
    bitmap.close();
    const pixels = context.getImageData(0, 0, canvas.width, canvas.height).data;

    // Check each quarter independently so a missing column of tiles cannot be
    // hidden by the correctly rendered side of the thumbnail.
    return Math.max(...[0, 1, 2, 3].map((quarter) => {
      const firstColumn = Math.floor((quarter * canvas.width) / 4);
      const endColumn = Math.floor(((quarter + 1) * canvas.width) / 4);
      let blank = 0;
      let samples = 0;
      for (let row = 0; row < canvas.height; row += 4) {
        for (let column = firstColumn; column < endColumn; column += 4) {
          const offset = 4 * (row * canvas.width + column);
          if (pixels.at(offset) === red && pixels.at(offset + 1) === green && pixels.at(offset + 2) === blue) {
            blank += 1;
          }
          samples += 1;
        }
      }
      return blank / samples;
    }));
  }, Array.from(png));
}

async function capture(page: Page, name: CaptureName, dashboardMap?: Locator): Promise<void> {
  await expect(page.getByText(/^Loading\b/)).toHaveCount(0);
  await expect(page.locator("footer")).toContainText("See DISCLAIMER.md.");
  await page.evaluate(async () => {
    await document.fonts.ready;
    await new Promise<void>((resolve) =>
      requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
    );
  });
  const path = `../docs/images/${name}.png`;
  if (!dashboardMap) {
    await page.screenshot({ ...screenshotOptions, path });
    return;
  }
  await expect(async () => {
    // Let the tiles settle before freezing the countdown for this frame.
    await page.clock.setFixedTime(new Date());
    const png = await page.screenshot(screenshotOptions) as Uint8Array;
    expect(await maxBlankQuarterShare(dashboardMap, png), "Gray background in a quarter of the map")
      .toBeLessThan(0.1);
    // The filename comes from the fixed CaptureName list.
    // eslint-disable-next-line security/detect-non-literal-fs-filename
    writeFileSync(path, png);
  }).toPass({ timeout: 10_000 });
}

for (const theme of ["light", "dark"] as const) {
  test(`landfall dashboard (${theme})`, async ({ page }) => {
    await page.addInitScript((choice) => {
      localStorage.setItem("weatherbot.theme", choice);
    }, theme);
    await page.goto("/");
    await expect(page.getByTestId("location-hero-headline")).toContainText("Level 5");
    const miniMap = page.getByTestId("mini-map-container");
    await expectBasemap(miniMap);
    await expect(page.locator("html")).toHaveClass(theme === "dark" ? /\bdark\b/ : /^(?!.*\bdark\b)/);
    await capture(page, theme === "dark" ? "dashboard-dark" : "dashboard", miniMap);
  });
}

test("landfall map", async ({ page }) => {
  await page.goto("/map");
  await expect(page.getByTestId("map-status-chip")).toContainText("live");
  await expect(page.locator('.leaflet-overlay-pane svg path:not([d="M0 0"])').first()).toBeVisible();
  await page.getByRole("button", { name: "Zoom out" }).click();
  await expectBasemap(page.locator(".leaflet-container"));
  await capture(page, "map");
});

test("historical replay", async ({ page }) => {
  await page.goto("/replay");
  await page.getByLabel("Replay storm").selectOption("AL052019");
  await page.getByLabel("Replay location").selectOption("Parliament Square");
  await expect(page.getByTestId("replay-banner")).toContainText("Dorian", { timeout: 30_000 });
  await expect(page.getByTestId("location-hero-headline")).toBeVisible();
  await expect(page.locator(".leaflet-overlay-pane svg path").first()).toBeVisible();
  await expectBasemap(page.getByTestId("replay-leaflet-map"));
  await capture(page, "replay");
});

test("landfall storms", async ({ page }) => {
  await page.goto("/storms");
  await expect(page.getByRole("heading", { name: "Demo — Hurricane" })).toBeVisible();
  await capture(page, "storms");
});

test("settings about", async ({ page }) => {
  await page.goto("/settings#about");
  await expect(page.getByRole("heading", { name: "Full Disclaimer" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "[logging] level", exact: true })).toBeVisible();
  await capture(page, "settings");
});
