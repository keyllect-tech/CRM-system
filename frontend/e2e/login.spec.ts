import { expect, test } from "@playwright/test";

test("guest is directed to the Russian sign-in page", async ({ page }) => {
  await page.goto("/");

  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "С возвращением" })).toBeVisible();
  await expect(page.getByLabel("Имя пользователя")).toBeVisible();
  await expect(page.getByLabel("Пароль", { exact: true })).toBeVisible();
});

test("an admin can navigate and sign out in a short window when the API is offline", async ({ page }) => {
  await page.setViewportSize({ width: 1100, height: 680 });
  await page.addInitScript(() => sessionStorage.setItem("access_token", "test-token"));
  await page.route("**/api/v1/me/", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: 7,
        username: "admin",
        first_name: "Store",
        last_name: "Admin",
        email: "",
        role: "ADMIN",
        business: { id: "store-business", name: "StorePCShop", slug: "storepcshop" },
      }),
    }),
  );
  await page.route("**/api/v1/health/", (route) =>
    route.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ status: "unhealthy" }) }),
  );
  await page.route("**/api/v1/dashboard/", (route) =>
    route.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ detail: "API недоступен" }) }),
  );
  await page.goto("/");

  await expect(page.getByRole("heading", { name: /Добро пожаловать/ })).toBeVisible();
  await expect(page.getByRole("navigation").getByRole("link", { name: "Клиенты" })).toBeVisible();
  await expect(page.getByText("API нет связи")).toBeVisible();

  const logout = page.getByRole("button", { name: "Выйти из аккаунта" });
  await expect(logout).toBeInViewport();
  await logout.click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "С возвращением" })).toBeVisible();
});

test("signing in after logout reloads data for the new session", async ({ page }) => {
  let dashboardRequests = 0;
  await page.addInitScript(() => sessionStorage.setItem("access_token", "first-token"));
  await page.route("**/api/v1/me/", (route) => route.fulfill({
    json: {
      id: 7,
      username: "admin",
      first_name: "",
      last_name: "",
      email: "",
      role: "ADMIN",
      business: { id: "store-business", name: "StorePCShop", slug: "storepcshop" },
    },
  }));
  await page.route("**/api/v1/health/", (route) => route.fulfill({ json: { status: "ok", database: "ok" } }));
  await page.route("**/api/v1/dashboard/", (route) => {
    dashboardRequests += 1;
    return route.fulfill({
      json: {
        customers_count: 0,
        orders_month_count: 0,
        active_products_count: 0,
        stock_units: 0,
        revenue_by_currency: [],
        daily_sales: [],
      },
    });
  });
  await page.route("**/api/v1/auth/token/", (route) => route.fulfill({ json: { access: "second-token", refresh: "second-refresh" } }));

  await page.goto("/");
  await expect.poll(() => dashboardRequests).toBe(1);
  await page.getByRole("button", { name: "Выйти из аккаунта" }).click();
  await page.getByLabel("Имя пользователя").fill("admin");
  await page.getByLabel("Пароль", { exact: true }).fill("test-password");
  await page.getByRole("button", { name: "Войти в систему" }).click();
  await expect.poll(() => dashboardRequests).toBe(2);
});

test("admin can add an employee using the employee API", async ({ page }) => {
  await page.addInitScript(() => sessionStorage.setItem("access_token", "test-token"));
  await page.route("**/api/v1/me/", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: 7,
        username: "admin",
        first_name: "Store",
        last_name: "Admin",
        email: "",
        role: "ADMIN",
        business: { id: "store-business", name: "StorePCShop", slug: "storepcshop" },
      }),
    }),
  );
  const employees = [{
    id: 44,
    user_id: 7,
    username: "admin",
    first_name: "Store",
    last_name: "Admin",
    email: "",
    role: "ADMIN",
    is_active: true,
    created_at: "2026-11-02T10:00:00Z",
    updated_at: "2026-11-02T10:00:00Z",
  }];
  await page.route("**/api/v1/employees/**", async (route) => {
    if (route.request().method() === "GET") {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ count: employees.length, next: null, previous: null, results: employees }),
      });
      return;
    }
    const body = route.request().postDataJSON() as Record<string, unknown>;
    expect(body.business).toBeUndefined();
    await route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify({
        id: 45,
        user_id: 8,
        username: body.username,
        first_name: body.first_name,
        last_name: body.last_name,
        email: body.email,
        role: body.role,
        is_active: true,
        created_at: "2026-11-02T10:00:00Z",
        updated_at: "2026-11-02T10:00:00Z",
      }),
    });
  });

  await page.goto("/employees");
  await expect(page.getByRole("heading", { name: "Сотрудники", level: 2 })).toBeVisible();
  await page.getByRole("button", { name: "Добавить сотрудника" }).click();
  await page.getByLabel("Логин").fill("new-cashier");
  await page.getByLabel("Имя", { exact: true }).fill("Новый");
  await page.getByLabel("Фамилия", { exact: true }).fill("Кассир");
  await page.getByLabel("Пароль").fill("V3ry-Strong!test-passphrase-2026");
  await page.getByRole("button", { name: "Сохранить" }).click();
  await expect(page.getByText("Сотрудник добавлен")).toBeVisible();
});

test("cashier cannot see or open employee management", async ({ page }) => {
  await page.addInitScript(() => sessionStorage.setItem("access_token", "test-token"));
  await page.route("**/api/v1/me/", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: 9,
        username: "cashier",
        first_name: "",
        last_name: "",
        email: "",
        role: "CASHIER",
        business: { id: "store-business", name: "StorePCShop", slug: "storepcshop" },
      }),
    }),
  );

  await page.goto("/employees");
  await expect(page).toHaveURL("/");
  await expect(page.getByRole("navigation").getByRole("link", { name: "Сотрудники" })).toHaveCount(0);
});

test("expired access token is refreshed and the protected request is retried once", async ({ page }) => {
  await page.addInitScript(() => {
    sessionStorage.setItem("access_token", "expired-access");
    sessionStorage.setItem("refresh_token", "valid-refresh");
  });
  let refreshRequests = 0;
  let profileRequests = 0;
  await page.route("**/api/v1/auth/token/refresh/", async (route) => {
    refreshRequests += 1;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ access: "new-access", refresh: "new-refresh" }),
    });
  });
  await page.route("**/api/v1/me/", async (route) => {
    profileRequests += 1;
    const authorization = route.request().headers().authorization;
    if (authorization !== "Bearer new-access") {
      await route.fulfill({ status: 401, contentType: "application/json", body: JSON.stringify({ detail: "expired" }) });
      return;
    }
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: 7,
        username: "admin",
        first_name: "Store",
        last_name: "Admin",
        email: "",
        role: "ADMIN",
        business: { id: "store-business", name: "StorePCShop", slug: "storepcshop" },
      }),
    });
  });
  await page.route("**/api/v1/dashboard/", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        customers_count: 0,
        orders_month_count: 0,
        active_products_count: 0,
        stock_units: 0,
        revenue_by_currency: [],
        daily_sales: [],
      }),
    }),
  );

  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Добро пожаловать/ })).toBeVisible();
  expect(profileRequests).toBeGreaterThanOrEqual(2);
  expect(profileRequests).toBeLessThanOrEqual(3);
  expect(refreshRequests).toBe(1);
});

test("revoked refresh token clears the session and redirects to sign-in without retry loop", async ({ page }) => {
  await page.addInitScript(() => {
    sessionStorage.setItem("access_token", "expired-access");
    sessionStorage.setItem("refresh_token", "revoked-refresh");
  });
  let refreshRequests = 0;
  let profileRequests = 0;
  await page.route("**/api/v1/auth/token/refresh/", async (route) => {
    refreshRequests += 1;
    await route.fulfill({ status: 401, contentType: "application/json", body: JSON.stringify({ detail: "invalid refresh" }) });
  });
  await page.route("**/api/v1/me/", async (route) => {
    profileRequests += 1;
    await route.fulfill({ status: 401, contentType: "application/json", body: JSON.stringify({ detail: "expired" }) });
  });

  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
  expect(profileRequests).toBe(1);
  expect(refreshRequests).toBe(1);
  expect(await page.evaluate(() => sessionStorage.getItem("access_token"))).toBeNull();
  expect(await page.evaluate(() => sessionStorage.getItem("refresh_token"))).toBeNull();
});

test("network failure during profile load shows retry state and does not refresh repeatedly", async ({ page }) => {
  await page.addInitScript(() => {
    sessionStorage.setItem("access_token", "valid-access");
    sessionStorage.setItem("refresh_token", "valid-refresh");
  });
  let refreshRequests = 0;
  await page.route("**/api/v1/me/", (route) => route.abort("failed"));
  await page.route("**/api/v1/auth/token/refresh/", async (route) => {
    refreshRequests += 1;
    await route.fulfill({ status: 500, contentType: "application/json", body: JSON.stringify({ detail: "server error" }) });
  });

  await page.goto("/");
  await expect(page.getByText("Не удалось загрузить профиль")).toBeVisible();
  expect(refreshRequests).toBe(0);
});

test("profile role changes are reflected after a foreground refresh", async ({ page }) => {
  await page.clock.install();
  await page.addInitScript(() => sessionStorage.setItem("access_token", "valid-access"));
  let profileRequests = 0;
  await page.route("**/api/v1/me/", async (route) => {
    profileRequests += 1;
    const role = profileRequests === 1 ? "ADMIN" : "MANAGER";
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: 7,
        username: "admin",
        first_name: "Store",
        last_name: "Admin",
        email: "",
        role,
        business: { id: "store-business", name: "StorePCShop", slug: "storepcshop" },
      }),
    });
  });
  await page.route("**/api/v1/employees/**", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ count: 0, next: null, previous: null, results: [] }),
    }),
  );

  await page.goto("/employees");
  await expect(page.getByRole("heading", { name: "Сотрудники", level: 2 })).toBeVisible();
  await page.clock.fastForward(30_001);
  await expect(page).toHaveURL("/");
  await expect(page.getByRole("navigation").getByRole("link", { name: "Сотрудники" })).toHaveCount(0);
  expect(profileRequests).toBeGreaterThanOrEqual(2);
});

test("product category, status and ordering filters reach the catalog API", async ({ page }) => {
  await page.addInitScript(() => sessionStorage.setItem("access_token", "valid-access"));
  await page.route("**/api/v1/me/", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: 7,
        username: "admin",
        first_name: "Store",
        last_name: "Admin",
        email: "",
        role: "ADMIN",
        business: { id: "store-business", name: "StorePCShop", slug: "storepcshop" },
      }),
    }),
  );
  const categoryRows = [
    { id: 7, name: "Процессоры", description: "", parent: null },
    { id: 8, name: "Для ПК", description: "", parent: 7 },
  ];
  await page.route("**/api/v1/categories/**", (route) => {
    if (route.request().method() === "POST") {
      const input = route.request().postDataJSON();
      expect(input).toEqual({ name: "Игровые", description: "", parent: 8 });
      const created = { ...input, id: 9 };
      categoryRows.push(created);
      return route.fulfill({ status: 201, json: created });
    }
    const remotePage = Number(new URL(route.request().url()).searchParams.get("page") ?? "1");
    return route.fulfill({ json: {
      count: categoryRows.length,
      next: remotePage === 1 ? "?page=2" : null,
      previous: null,
      results: remotePage === 1 ? categoryRows.slice(0, 1) : categoryRows.slice(1),
    } });
  });
  await page.route("**/api/v1/suppliers/**", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ count: 0, next: null, previous: null, results: [] }) }),
  );
  const productRequests: URL[] = [];
  await page.route("**/api/v1/products/**", async (route) => {
    productRequests.push(new URL(route.request().url()));
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ count: 0, next: null, previous: null, results: [] }),
    });
  });

  await page.goto("/products");
  await expect(page.getByRole("heading", { name: "Каталог товаров" })).toBeVisible();
  const parent = page.getByLabel("Родительская категория");
  await expect(parent.getByRole("option", { name: "Процессоры / Для ПК", exact: true })).toHaveCount(1);
  await page.getByLabel("Название категории").fill("Игровые");
  await parent.selectOption("8");
  await page.getByRole("button", { name: "Добавить категорию" }).click();
  await expect(page.getByLabel("Фильтр по категории").getByRole("option", {
    name: "Процессоры / Для ПК / Игровые",
  })).toHaveCount(1);
  await page.getByLabel("Действие").selectOption("7");
  await expect(parent.getByRole("option")).toHaveCount(1);

  await page.getByLabel("Фильтр по категории").selectOption("7");
  await page.getByLabel("Фильтр по статусу").selectOption("false");
  await page.getByLabel("Сортировка товаров").selectOption("-unit_price");
  await expect.poll(() => productRequests.some((url) =>
    url.searchParams.get("category") === "7"
    && url.searchParams.get("active") === "false"
    && url.searchParams.get("ordering") === "-unit_price",
  )).toBe(true);
});
