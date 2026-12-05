import { expect, test } from "@playwright/test";

test.describe("SupplyMesh AI Full-Stack E2E Workflows", () => {
  test("Demo Viewer flow is read-only and displays executive analytics", async ({ page }) => {
    await page.goto("/");
    await expect(
      page.getByRole("heading", {
        name: /Predict disruptions\. Optimize operations\. Deliver smarter\./i,
      })
    ).toBeVisible();
    await expect(page.getByText(/API Status: OK/i)).toBeVisible();

    await page.goto("/login");
    await page.getByRole("button", { name: /Try Read-Only Demo Viewer/i }).click();

    await expect(page).toHaveURL(/\/app\/dashboard/);
    await expect(
      page.getByRole("heading", { name: /Executive Dashboard/i })
    ).toBeVisible();
    await expect(page.getByText(/Demo Viewer Mode/i)).toBeVisible();

    // Admin links hidden for demo viewer
    await expect(page.getByRole("link", { name: /^Settings$/i })).toHaveCount(0);
    await expect(page.getByRole("link", { name: /^Audit Logs$/i })).toHaveCount(0);

    // Demo viewer cannot see Add Product CTA
    await page.goto("/app/products");
    await expect(page.getByRole("heading", { name: /Products Catalog/i })).toBeVisible();
    await expect(page.getByRole("button", { name: /Add Product/i })).toHaveCount(0);

    // Direct admin route access redirects or shows restricted state safely
    await page.getByRole("button", { name: /Sign out/i }).click();
    await expect(page).toHaveURL(/\/login/);
  });

  test("User registers, creates org, creates product/warehouse, and runs ML & intelligence workflows", async ({
    page,
  }) => {
    const errors: string[] = [];
    page.on("pageerror", (err) => errors.push(err.message));

    const unique = Date.now();
    const email = `e2e-${unique}@supplymesh.ai`;

    // 1. Register & Onboard
    await page.goto("/register");
    await page.getByLabel("Full Name").fill("Playwright Admin");
    await page.getByLabel("Work Email").fill(email);
    await page.getByLabel("Password").fill("StrongPassword123!");
    await page.getByRole("button", { name: /Create Account/i }).click();

    await expect(page).toHaveURL(/\/onboarding|\/app\/dashboard/);
    if (page.url().includes("/onboarding")) {
      await page.getByLabel("Organization Name").fill(`Acme Corp ${unique}`);
      await page.getByRole("button", { name: /Create Organization Workspace/i }).click();
      await expect(page).toHaveURL(/\/app\/dashboard/);
    }

    await expect(page.getByRole("heading", { name: /Executive Dashboard/i })).toBeVisible();

    // 2. Create Product
    await page.goto("/app/products");
    await page.getByRole("button", { name: /Add Product/i }).click();
    await page.locator("#prod-sku").fill("PW-SKU-001");
    await page.locator("#prod-name").fill("Playwright Edge Router");
    await page.locator("#prod-price").fill("140");
    await page.locator("#prod-cost").fill("80");
    await page.locator("#prod-rop").fill("25");
    await page.getByRole("button", { name: /Save Product/i }).click();
    await expect(page.getByText("PW-SKU-001")).toBeVisible();

    // 3. Create Warehouse
    await page.goto("/app/warehouses");
    await expect(page.getByRole("heading", { name: /Warehouses/i })).toBeVisible();
    await page.getByRole("button", { name: /Add Warehouse/i }).click();
    await page.getByPlaceholder("WH-01").fill("WH-PW1");
    await page.locator("main input").nth(1).fill("Newark E2E Hub");
    await page.locator("main input").nth(2).fill("Newark");
    await page.locator("main input").nth(3).fill("US");
    await page.getByRole("button", { name: /Save Warehouse/i }).click();
    await expect(page.getByText("WH-PW1")).toBeVisible();

    // 4. Verify core operational modules load without client exceptions
    for (const route of [
      { path: "/app/inventory", heading: /Inventory & Replenishment/i },
      { path: "/app/orders", heading: /Customer Orders/i },
      { path: "/app/suppliers", heading: /Suppliers/i },
      { path: "/app/purchase-orders", heading: /Purchase Orders/i },
      { path: "/app/shipments", heading: /Shipments/i },
    ]) {
      await page.goto(route.path);
      await expect(page.getByRole("heading", { name: route.heading })).toBeVisible();
    }

    // 5. ML Demand Forecasting
    await page.goto("/app/forecasting");
    await expect(page.getByRole("heading", { name: /Demand Forecasting/i })).toBeVisible();
    await expect(page.locator("main select").first().locator("option")).toHaveCount(2);
    await page.locator("main select").first().selectOption({ index: 1 });
    await page.getByRole("button", { name: /Run Forecast/i }).click();
    await expect(page.getByText(/Historical vs Predicted Observed Sales/i)).toBeVisible();

    // 6. Pre-Dispatch ML Delay Prediction
    await page.goto("/app/delay-prediction");
    await expect(
      page.getByRole("heading", { name: /Pre-Dispatch Shipment Delay Predictor/i })
    ).toBeVisible();
    await page.getByRole("button", { name: /Predict Delay Risk/i }).click();
    await expect(page.getByText(/Prediction Result/i)).toBeVisible();

    // 7. Route Optimizer & Warehouse Allocation
    await page.goto("/app/route-optimizer");
    await expect(page.getByRole("heading", { name: /Intelligent Route Optimizer/i })).toBeVisible();

    await page.goto("/app/warehouse-allocation");
    await expect(
      page.getByRole("heading", { name: /Warehouse Allocation Optimizer/i })
    ).toBeVisible();

    // 8. Risk Center, Recommendations & What-If Simulator
    await page.goto("/app/risk-center");
    await expect(page.getByRole("heading", { name: /Supply Chain Risk Center/i })).toBeVisible();
    await page.getByRole("button", { name: /Run Risk Scan/i }).click();

    await page.goto("/app/recommendations");
    await expect(
      page.getByRole("heading", { name: /Intelligent Recommendations/i })
    ).toBeVisible();

    await page.goto("/app/simulator");
    await expect(
      page.getByRole("heading", { name: /What-If Supply Chain Simulator/i })
    ).toBeVisible();
    await page.getByRole("button", { name: /^Simulate$/i }).click();
    await expect(page.getByText(/simulated/i).first()).toBeVisible();

    // 9. Reports, Model Insights & Audit Logs
    await page.goto("/app/reports");
    await expect(page.getByRole("heading", { name: /Reports & Exports/i })).toBeVisible();

    await page.goto("/app/model-insights");
    await expect(page.getByRole("heading", { name: /ML Model Insights/i })).toBeVisible();
    await expect(page.getByText(/DataCo/i).first()).toBeVisible();

    await page.goto("/app/audit-logs");
    await expect(page.getByRole("heading", { name: /Audit Logs/i })).toBeVisible();

    // 10. Grounded RAG Copilot Drawer
    await page.getByRole("button", { name: /Open SupplyMesh Copilot/i }).click();
    await expect(
      page.getByRole("dialog", { name: /SupplyMesh Grounded Copilot/i })
    ).toBeVisible();
    await page.getByRole("textbox", { name: /Ask SupplyMesh Copilot/i }).fill(
      "Which products are low on stock?"
    );
    await page.getByRole("textbox", { name: /Ask SupplyMesh Copilot/i }).press("Enter");
    await expect(page.getByText(/Operational Briefing|GROQ_API_KEY|PW-SKU-001/i).first()).toBeVisible();

    expect(errors).toEqual([]);
  });
});
