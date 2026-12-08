// @ts-check
const base = require('@playwright/test');
const AxeBuilder = require('@axe-core/playwright').default;
const { test: fixtureTest, expect, BILLS_FIXTURE } = require('../support/fixture-test');

/**
 * Session-date parsing (ADO #3123), search label (ADO #3125), 320px reflow
 * (ADO #3126) and the floating Guest panel (ADO #3127).
 */
const test = base.test;
const appReady = (page) => expect(page.locator('#daysLeftLabel')).not.toHaveText('Days Remaining');

const EMPTY_BILLS = JSON.stringify({
  lastSync: '2026-12-08T00:00:00', sessionYear: 2027, biennium: '2027-28',
  totalBills: 0, bills: [],
});

async function mockEmpty(page) {
  await page.route('**/data/bills.json*', (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: EMPTY_BILLS })
  );
}

/** Document-level horizontal overflow in px (0 when none). */
const overflowPx = (page) =>
  page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);

// ---------------------------------------------------------------- #3123
test.describe('Session start and end use the Pacific calendar date', () => {
  test.use({ timezoneId: 'America/Los_Angeles' });

  test('Jan 10 at 5 pm Pacific is still pre-session', async ({ page }) => {
    await page.clock.install({ time: new Date('2027-01-10T17:00:00-08:00') });
    await page.goto('/');
    await expect(page.locator('#daysLeftLabel')).toHaveText('Days Until Session');
    await expect(page.locator('#daysLeft')).toHaveText('1');
  });

  test('Jan 11 at 8 am Pacific shows the session as started', async ({ page }) => {
    await page.clock.install({ time: new Date('2027-01-11T08:00:00-08:00') });
    await page.goto('/');
    await expect(page.locator('#daysLeftLabel')).toHaveText('Days Remaining');
  });

  test('the convening date reads January 11, 2027 in the empty state', async ({ page }) => {
    await mockEmpty(page);
    await page.clock.install({ time: new Date('2027-01-10T17:00:00-08:00') });
    await page.goto('/');
    await expect(page.locator('#emptyState')).toContainText('convenes January 11, 2027');
  });

  test('the session is still running on the evening of the last day', async ({ page }) => {
    await page.clock.install({ time: new Date('2027-04-25T20:00:00-07:00') });
    await page.goto('/');
    await expect(page.locator('#daysLeftLabel')).toHaveText('Days Remaining');
  });
});

// ---------------------------------------------------------------- #3125
async function searchGeometry(page) {
  return page.evaluate(() => {
    const input = document.getElementById('searchInput');
    const label = document.querySelector('label[for="searchInput"]');
    if (!label) return null;
    const i = input.getBoundingClientRect();
    const l = label.getBoundingClientRect();
    const cs = getComputedStyle(input);
    const textLeft = i.left + parseFloat(cs.paddingLeft) + parseFloat(cs.borderLeftWidth);
    const textTop = i.top + parseFloat(cs.paddingTop);
    const overlapsBox = l.left < i.right && l.right > i.left && l.top < i.bottom && l.bottom > i.top;
    const overlapsText = l.right > textLeft && l.left < i.right && l.bottom > textTop && l.top < i.bottom;
    return { overlapsBox, overlapsText, labelVisible: l.width > 0 && l.height > 0 };
  });
}

test.describe('Search label does not overlap the input', () => {
  for (const width of [320, 1280, 1440]) {
    test(`label sits outside the input box at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.goto('/');
      await appReady(page);
      const g = await searchGeometry(page);
      expect(g, 'a <label for="searchInput"> must exist').not.toBeNull();
      expect(g.labelVisible).toBe(true);
      expect(g.overlapsText).toBe(false);
      expect(g.overlapsBox).toBe(false);
    });
  }

  test('label stays associated and the control is named by it', async ({ page }) => {
    await page.goto('/');
    await appReady(page);
    await expect(page.getByLabel('Search', { exact: true })).toHaveAttribute('id', 'searchInput');
    await expect(page.locator('label[for="searchInput"]')).toBeVisible();
  });

  test('no overlap at 200% zoom (640px equivalent)', async ({ page }) => {
    await page.setViewportSize({ width: 640, height: 450 });
    await page.goto('/');
    await appReady(page);
    const g = await searchGeometry(page);
    expect(g && g.overlapsBox).toBe(false);
  });

  test('has no axe violations on the search box', async ({ page }) => {
    await page.goto('/');
    await appReady(page);
    const results = await new AxeBuilder({ page }).include('.search-box').analyze();
    expect(results.violations).toEqual([]);
  });
});

// ---------------------------------------------------------------- #3126
test.describe('No horizontal overflow at 320px', () => {
  test.use({ viewport: { width: 320, height: 800 } });

  fixtureTest('main view with bills', async ({ page }) => {
    await page.goto('/');
    await expect(page.locator('.bill-card').first()).toBeVisible();
    expect(await overflowPx(page)).toBeLessThanOrEqual(0);
  });

  test('empty state', async ({ page }) => {
    await mockEmpty(page);
    await page.goto('/');
    await expect(page.locator('#emptyState')).toBeVisible();
    expect(await overflowPx(page)).toBeLessThanOrEqual(0);
  });

  fixtureTest('Passed in 2025-26 view', async ({ page }) => {
    await page.goto('/');
    await appReady(page);
    await page.locator('#archiveNavLink').click();
    await expect(page.locator('#archiveView')).toBeVisible();
    await expect(page.locator('#archiveCards > li').first()).toBeVisible();
    expect(await overflowPx(page)).toBeLessThanOrEqual(0);
  });
});

// ---------------------------------------------------------------- #3127
async function panelOverlaps(page) {
  return page.evaluate(() => {
    const panel = document.getElementById('userPanel').getBoundingClientRect();
    const targets = [...document.querySelectorAll(
      '.bill-card, .bill-card button, #emptyState, #emptyState a, .controls, footer, .stat-card'
    )].filter((el) => el.getClientRects().length);
    const hits = [];
    for (const el of targets) {
      const r = el.getBoundingClientRect();
      const x = r.left < panel.right && r.right > panel.left;
      const y = r.top < panel.bottom && r.bottom > panel.top;
      if (x && y) hits.push(el.className || el.tagName);
    }
    return hits;
  });
}

test.describe('Guest panel never covers page content', () => {
  for (const [width, height] of [[1280, 800], [1440, 900], [390, 844]]) {
    fixtureTest(`no overlap with bill cards while scrolling at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await page.goto('/');
      await expect(page.locator('.bill-card').first()).toBeVisible();
      const steps = [0, 400, 900, 1600, 2600, 100000];
      for (const y of steps) {
        await page.evaluate((top) => window.scrollTo(0, top), y);
        expect(await panelOverlaps(page), `scrollY=${y}`).toEqual([]);
      }
    });

    test(`no overlap with the empty state at ${width}px`, async ({ page }) => {
      await mockEmpty(page);
      await page.setViewportSize({ width, height });
      await page.goto('/');
      await expect(page.locator('#emptyState')).toBeVisible();
      expect(await panelOverlaps(page)).toEqual([]);
    });
  }

  test('panel is not fixed-position', async ({ page }) => {
    await page.goto('/');
    await appReady(page);
    await expect(page.locator('#userPanel')).not.toHaveCSS('position', 'fixed');
  });

  test('tracked count, notes count and name editing are reachable by keyboard', async ({ page }) => {
    await page.goto('/');
    await appReady(page);
    await expect(page.locator('#userTrackedCount')).toBeVisible();
    await expect(page.locator('#userNotesCount')).toBeVisible();
    const name = page.locator('#userName');
    await name.focus();
    await expect(name).toBeFocused();
    page.once('dialog', (d) => d.dismiss());
    await page.keyboard.press('Enter');
  });

  fixtureTest('focused bill-card controls and the panel controls are not obscured', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/');
    await expect(page.locator('.bill-card').first()).toBeVisible();
    const seen = new Set();
    for (let i = 0; i < 80; i++) {
      await page.keyboard.press('Tab');
      const covered = await page.evaluate(() => {
        const el = document.activeElement;
        if (!el || el === document.body) return false;
        const r = el.getBoundingClientRect();
        const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
        return !!top && top !== el && !el.contains(top) && !top.contains(el);
      });
      expect(covered).toBe(false);
      seen.add(await page.evaluate(() => document.activeElement && document.activeElement.id));
    }
  });
});

// ---------------------------------------------------------------- panel controls
test.describe('Tracker panel controls', () => {
  test('notes toggle has a descriptive name, aria-expanded and aria-controls', async ({ page }) => {
    await page.goto('/');
    await appReady(page);
    const btn = page.locator('#expandBtn');
    await expect(btn).toHaveAccessibleName(/saved notes/i);
    await expect(btn).toHaveAttribute('aria-expanded', 'false');
    await expect(btn).toHaveAttribute('aria-controls', 'userNotesSection');
    await expect(page.locator('#expandBtn [aria-hidden="true"]')).toHaveCount(1);
    await expect(page.locator('#userNotesSection')).toBeHidden();
    await btn.focus();
    await page.keyboard.press('Enter');
    await expect(btn).toHaveAttribute('aria-expanded', 'true');
    await expect(btn).toHaveAccessibleName(/hide saved notes/i);
    await expect(page.locator('#userNotesSection')).toBeVisible();
    const box = await btn.boundingBox();
    expect(box.width).toBeGreaterThanOrEqual(24);
    expect(box.height).toBeGreaterThanOrEqual(24);
  });

  test('notes toggle is hidden and not focusable while the panel is collapsed', async ({ page }) => {
    await page.goto('/');
    await appReady(page);
    await page.locator('#userAvatar').click();
    await expect(page.locator('#userPanel')).toHaveClass(/panel-collapsed/);
    await expect(page.locator('#expandBtn')).toBeHidden();
    await expect(page.locator('#userNotesSection')).toBeHidden();
    await page.locator('#userAvatar').click();
    await expect(page.locator('#expandBtn')).toBeVisible();
  });

  test('skip link is early in tab order, visible on focus, and moves focus to the panel', async ({ page }) => {
    await page.goto('/');
    await appReady(page);
    const link = page.getByRole('link', { name: /my tracker/i });
    // The dismissible banner (when shown) is first; the skip link is next.
    for (let i = 0; i < 2 && !(await link.evaluate((el) => el === document.activeElement)); i++) {
      await page.keyboard.press('Tab');
    }
    await expect(link).toBeFocused();
    const box = await link.boundingBox();
    expect(box.width).toBeGreaterThan(24);
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.y).toBeGreaterThanOrEqual(0);
    await page.keyboard.press('Enter');
    await expect(page.locator('#userPanel')).toBeFocused();
    await expect(page.locator('#userPanel')).toBeInViewport();
  });

  test('skip link expands a collapsed panel before focusing it', async ({ page }) => {
    await page.goto('/');
    await appReady(page);
    await page.locator('#userAvatar').click();
    await page.getByRole('link', { name: /my tracker/i }).focus();
    await page.keyboard.press('Enter');
    await expect(page.locator('#userPanel')).not.toHaveClass(/panel-collapsed/);
    await expect(page.locator('#userPanel')).toBeFocused();
  });
});
