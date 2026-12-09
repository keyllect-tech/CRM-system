function getApiBaseUrl(): string {
  if (import.meta.env.DEV) return "";

  const configuredUrl = import.meta.env.VITE_API_BASE_URL?.trim();
  if (!configuredUrl) return "";

  let url: URL;
  try {
    url = new URL(configuredUrl);
  } catch {
    return "";
  }

  const hostname = url.hostname.toLowerCase().replace(/\.$/, "");
  const isLoopback =
    hostname === "localhost" ||
    hostname.endsWith(".localhost") ||
    hostname === "[::1]" ||
    hostname === "0.0.0.0" ||
    /^127\./.test(hostname);
  if (
    url.protocol !== "https:" ||
    url.username ||
    url.password ||
    url.pathname !== "/" ||
    url.search ||
    url.hash ||
    isLoopback
  ) {
    return "";
  }

  return url.origin;
}

const API_BASE = getApiBaseUrl();

export type TokenPair = {
  access: string;
  refresh: string;
};

export type BusinessRole = "ADMIN" | "MANAGER" | "CASHIER" | "STOREKEEPER";

export type CurrentProfile = {
  id: number;
  username: string;
  first_name: string;
  last_name: string;
  email: string;
  role: BusinessRole;
  business: { id: string; name: string; slug: string };
};

export type Employee = {
  id: number;
  user_id: number;
  username: string;
  first_name: string;
  last_name: string;
  email: string;
  role: BusinessRole;
  is_active: boolean;
  created_at: string;
  updated_at: string;
};

export type PaginatedResponse<T> = {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
};

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = "ApiError";
  }
}

async function rawApiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  if (!import.meta.env.DEV && !API_BASE) {
    throw new ApiError(
      "Production API URL is not configured. Ask the administrator to build the app with the HTTPS CRM API URL.",
      0,
    );
  }
  const token = sessionStorage.getItem("access_token");
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      Accept: "application/json",
      ...(init.body && !(init.body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...init.headers,
    },
  });

  if (!response.ok) {
    const body = await response.json().catch(() => null) as {
      detail?: string;
      error?: { message?: string; details?: Record<string, unknown> | string };
    } | null;
    const details = body?.error?.details;
    const fieldErrors = details && typeof details === "object"
      ? Object.entries(details).map(([field, messages]) => {
        const text = Array.isArray(messages) ? messages.join(", ") : String(messages);
        return `${field}: ${text}`;
      }).join("; ")
      : typeof details === "string" ? details : undefined;
    throw new ApiError(
      body?.detail ?? fieldErrors ?? body?.error?.message ?? `Ошибка API (${response.status})`,
      response.status,
    );
  }

  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

let refreshRequest: Promise<string | null> | null = null;

function refreshAccessToken(): Promise<string | null> {
  if (refreshRequest) return refreshRequest;
  refreshRequest = performTokenRefresh().finally(() => {
    refreshRequest = null;
  });
  return refreshRequest;
}

async function performTokenRefresh(): Promise<string | null> {
  const refresh = sessionStorage.getItem("refresh_token");
  if (!refresh) return null;
  const response = await fetch(`${API_BASE}/api/v1/auth/token/refresh/`, {
    method: "POST",
    headers: { Accept: "application/json", "Content-Type": "application/json" },
    body: JSON.stringify({ refresh }),
  });
  if (response.status === 401) return null;
  if (!response.ok) {
    throw new ApiError(`Не удалось обновить токен (${response.status})`, response.status);
  }
  const tokens = await response.json() as Partial<TokenPair>;
  if (!tokens.access) return null;
  sessionStorage.setItem("access_token", tokens.access);
  if (tokens.refresh) sessionStorage.setItem("refresh_token", tokens.refresh);
  return tokens.access;
}

export async function apiRequest<T>(
  path: string,
  init: RequestInit = {},
  retryAfterRefresh = true,
): Promise<T> {
  try {
    return await rawApiRequest<T>(path, init);
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401 || !retryAfterRefresh || path.includes("/auth/token")) {
      throw error;
    }
    const token = await refreshAccessToken();
    if (token) {
      try {
        return await rawApiRequest<T>(path, init);
      } catch (retryError) {
        if (retryError instanceof ApiError && retryError.status === 401) {
          signOut();
          window.dispatchEvent(new Event("storepcshop:unauthorized"));
        }
        throw retryError;
      }
    }
    signOut();
    window.dispatchEvent(new Event("storepcshop:unauthorized"));
    throw error;
  }
}

export async function signIn(username: string, password: string): Promise<void> {
  const tokens = await apiRequest<TokenPair>("/api/v1/auth/token/", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
  sessionStorage.setItem("access_token", tokens.access);
  sessionStorage.setItem("refresh_token", tokens.refresh);
}

export function getCurrentProfile(): Promise<CurrentProfile> {
  return apiRequest<CurrentProfile>("/api/v1/me/");
}

export function getEmployees(page: number): Promise<PaginatedResponse<Employee>> {
  return apiRequest<PaginatedResponse<Employee>>(`/api/v1/employees/?page=${page}`);
}

export type EmployeeInput = {
  username: string;
  first_name: string;
  last_name: string;
  email: string;
  password: string;
  role: BusinessRole;
};

export type EmployeeUpdate = Partial<
  Pick<Employee, "first_name" | "last_name" | "email" | "role" | "is_active">
>;

export type Customer = {
  id: number;
  kind: "individual" | "company";
  name: string;
  phone: string;
  email: string;
  address: string;
  notes: string;
};

export type Category = {
  id: number;
  name: string;
  description: string;
  parent: number | null;
  photo_url?: string | null;
};

export type Supplier = {
  id: number;
  name: string;
  contact_name: string;
  email: string;
  phone: string;
  website: string;
  notes: string;
  created_at: string;
};

export type ProductImage = {
  id?: number;
  image_url: string;
  alt_text: string;
  position: number;
};

export type Product = {
  id: number;
  sku: string;
  name: string;
  description: string;
  category: number | null;
  supplier: number | null;
  unit_price: string;
  purchase_price: string | null;
  currency: "UZS" | "USD";
  barcode: string;
  specifications: Record<string, string>;
  active: boolean;
  show_in_storefront: boolean;
  images: ProductImage[];
  available_stock: number;
  created_at: string;
  updated_at: string;
};

export type Warehouse = {
  id: number;
  name: string;
  code: string;
  address: string;
  active: boolean;
};

export type StockMovement = {
  id: number;
  product: number;
  product_sku: string;
  product_name: string;
  kind: "receipt" | "issue" | "adjustment" | "transfer";
  quantity: number;
  source_warehouse: number | null;
  source_warehouse_name: string | null;
  destination_warehouse: number | null;
  destination_warehouse_name: string | null;
  unit_cost: string | null;
  reference: string;
  note: string;
  occurred_at: string;
  created_at: string;
};

export type Order = {
  id: number;
  number: string;
  customer: number | null;
  customer_name: string;
  customer_phone?: string;
  delivery_address?: string;
  status: string;
  currency: "UZS" | "USD";
  discount_amount: string;
  total: string;
  paid_amount: string;
  balance_due: string;
  items: Array<{
    id: number;
    product: number;
    product_sku: string;
    product_name: string;
    quantity: number;
    unit_price: string;
    line_total: string;
  }>;
  owner: number;
  owner_name: string;
  notes: string;
  placed_at: string | null;
  created_at: string;
};

export type FinancialTransaction = {
  id: number;
  kind: "payment" | "expense" | "refund";
  amount: string;
  currency: "UZS" | "USD";
  occurred_at: string;
  reference: string;
  description: string;
  recorded_by: number | null;
  supplier_name: string;
  expense_category: string;
  payment_method: string;
};

export type RepairRequest = {
  id: number;
  number: string;
  product: number;
  product_name: string;
  contact: number | null;
  contact_name: string;
  warranty: number | null;
  status: "open" | "diagnosis" | "in_progress" | "waiting_parts" | "completed" | "cancelled";
  problem_description: string;
  diagnosis: string;
  resolution: string;
  assigned_to: number | null;
  received_at: string;
  completed_at: string | null;
};

export type Warranty = {
  id: number;
  order_item: number;
  order_number: string;
  product_name: string;
  serial_number: string;
  starts_on: string;
  ends_on: string;
  terms: string;
};

export type Contact = {
  id: number;
  organization: number;
  first_name: string;
  last_name: string;
  email: string;
  phone: string;
  title: string;
};

export type Organization = {
  id: number;
  name: string;
  website: string;
  phone: string;
};

export type Notification = {
  id: number;
  kind: "info" | "success" | "warning" | "action";
  title: string;
  message: string;
  target_url: string;
  created_at: string;
  read_at: string | null;
};

export type DashboardStats = {
  customers_count: number;
  orders_month_count: number;
  active_products_count: number;
  stock_units: number;
  revenue_by_currency: Array<{ currency: string; amount: string }>;
  daily_sales: Array<{ date: string; UZS: string; USD: string }>;
};

export type ApiHealth = { status: "ok"; database: "ok" };

function pagePath(resource: string, page: number, search = "") {
  const query = new URLSearchParams({ page: String(page) });
  if (search.trim()) query.set("search", search.trim());
  return `/api/v1/${resource}/?${query.toString()}`;
}

export function getDashboardStats(): Promise<DashboardStats> {
  return apiRequest<DashboardStats>("/api/v1/dashboard/");
}

export function getApiHealth(): Promise<ApiHealth> {
  return apiRequest<ApiHealth>("/api/v1/health/", {}, false);
}

export function getCustomers(page = 1, search = ""): Promise<PaginatedResponse<Customer>> {
  return apiRequest(pagePath("customers", page, search));
}

export async function getAllCustomers(): Promise<Customer[]> {
  const customers: Customer[] = [];
  let page = 1;
  while (true) {
    const response = await getCustomers(page);
    customers.push(...response.results);
    if (!response.next) return customers;
    page += 1;
  }
}

export type CustomerInput = Omit<Customer, "id">;

export function createCustomer(input: CustomerInput): Promise<Customer> {
  return apiRequest("/api/v1/customers/", { method: "POST", body: JSON.stringify(input) });
}

export function updateCustomer(id: number, input: Partial<CustomerInput>): Promise<Customer> {
  return apiRequest(`/api/v1/customers/${id}/`, { method: "PATCH", body: JSON.stringify(input) });
}

export function deleteCustomer(id: number): Promise<void> {
  return apiRequest(`/api/v1/customers/${id}/`, { method: "DELETE" });
}

export function getCategories(page = 1, search = ""): Promise<PaginatedResponse<Category>> {
  return apiRequest(pagePath("categories", page, search));
}

export async function getAllCategories(): Promise<Category[]> {
  const categories: Category[] = [];
  for (let page = 1; ; page += 1) {
    const response = await getCategories(page);
    categories.push(...response.results);
    if (!response.next) return categories;
  }
}

export type CategoryInput = Omit<Category, "id" | "photo_url"> & { remove_photo?: boolean };

function catalogRequestBody(input: object, photos: File[]) {
  if (!photos.length) return JSON.stringify(input);
  const form = new FormData();
  form.append("payload", JSON.stringify(input));
  for (const file of photos) form.append("photos", file);
  return form;
}

export function createCategory(input: CategoryInput, photos: File[] = []): Promise<Category> {
  return apiRequest("/api/v1/categories/", { method: "POST", body: catalogRequestBody(input, photos) });
}

export function updateCategory(id: number, input: CategoryInput, photos: File[] = []): Promise<Category> {
  return apiRequest(`/api/v1/categories/${id}/`, { method: "PATCH", body: catalogRequestBody(input, photos) });
}

export function getSuppliers(page = 1, search = ""): Promise<PaginatedResponse<Supplier>> {
  return apiRequest(pagePath("suppliers", page, search));
}

export type SupplierInput = Omit<Supplier, "id" | "created_at">;

export function createSupplier(input: SupplierInput): Promise<Supplier> {
  return apiRequest("/api/v1/suppliers/", { method: "POST", body: JSON.stringify(input) });
}

export function updateSupplier(id: number, input: Partial<SupplierInput>): Promise<Supplier> {
  return apiRequest(`/api/v1/suppliers/${id}/`, { method: "PATCH", body: JSON.stringify(input) });
}

export function deleteSupplier(id: number): Promise<void> {
  return apiRequest(`/api/v1/suppliers/${id}/`, { method: "DELETE" });
}

export function getProducts(
  page = 1,
  search = "",
  filters: { category?: number; active?: "true" | "false"; ordering?: string } = {},
): Promise<PaginatedResponse<Product>> {
  const query = new URLSearchParams({ page: String(page) });
  if (search.trim()) query.set("search", search.trim());
  if (filters.category) query.set("category", String(filters.category));
  if (filters.active) query.set("active", filters.active);
  if (filters.ordering) query.set("ordering", filters.ordering);
  return apiRequest(`/api/v1/products/?${query.toString()}`);
}

export async function getAllProducts(
  filters: { category?: number; active?: "true" | "false"; ordering?: string } = {},
): Promise<Product[]> {
  const products: Product[] = [];
  let page = 1;
  while (true) {
    const response = await getProducts(page, "", filters);
    products.push(...response.results);
    if (!response.next) return products;
    page += 1;
  }
}

export type ProductInput = Omit<Product, "id" | "available_stock" | "created_at" | "updated_at" | "images"> & {
  remove_image_ids?: number[];
};

export function createProduct(input: ProductInput, photos: File[] = []): Promise<Product> {
  return apiRequest("/api/v1/products/", { method: "POST", body: catalogRequestBody(input, photos) });
}

export function updateProduct(id: number, input: Partial<ProductInput>, photos: File[] = []): Promise<Product> {
  return apiRequest(`/api/v1/products/${id}/`, { method: "PATCH", body: catalogRequestBody(input, photos) });
}

export function archiveProduct(id: number): Promise<void> {
  return apiRequest(`/api/v1/products/${id}/`, { method: "DELETE" });
}

export function getWarehouses(): Promise<PaginatedResponse<Warehouse>> {
  return apiRequest("/api/v1/warehouses/");
}

export function getStockMovements(page = 1): Promise<PaginatedResponse<StockMovement>> {
  return apiRequest(pagePath("stock-movements", page));
}

export type StockMovementInput = {
  product: number;
  kind: StockMovement["kind"];
  quantity: number;
  source_warehouse?: number | null;
  destination_warehouse?: number | null;
  unit_cost?: string | null;
  reference?: string;
  note?: string;
};

export function createStockMovement(input: StockMovementInput): Promise<StockMovement> {
  return apiRequest("/api/v1/stock-movements/", { method: "POST", body: JSON.stringify(input) });
}

export function getOrders(page = 1): Promise<PaginatedResponse<Order>> {
  return apiRequest(pagePath("orders", page));
}

export type OrderInput = {
  customer?: number | null;
  currency: "UZS" | "USD";
  discount_amount: string;
  initial_payment_amount: string;
  payment_method: "cash" | "card" | "bank_transfer" | "other";
  notes: string;
  items: Array<{ product: number; quantity: number }>;
};

export function createOrder(input: OrderInput, idempotencyKey: string): Promise<Order> {
  return apiRequest("/api/v1/orders/", {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey },
    body: JSON.stringify(input),
  });
}

export function createOrderPayment(
  orderId: number,
  input: { amount: string; method: "cash" | "card" | "bank_transfer" | "other" },
  idempotencyKey: string,
): Promise<Order> {
  return apiRequest(`/api/v1/orders/${orderId}/payments/`, {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey },
    body: JSON.stringify(input),
  });
}

export function updateWebsiteOrder(orderId: number, action: "fulfill" | "cancel"): Promise<Order> {
  return apiRequest(`/api/v1/orders/${orderId}/${action}-website/`, { method: "POST" });
}

export function getFinancialTransactions(
  page = 1,
): Promise<PaginatedResponse<FinancialTransaction>> {
  return apiRequest(pagePath("financial-transactions", page));
}

export type ExpenseInput = {
  amount: string;
  currency: "UZS" | "USD";
  category: string;
  description: string;
  reference: string;
  receipt_reference: string;
  supplier: number | null;
};

export function createExpense(input: ExpenseInput): Promise<FinancialTransaction> {
  return apiRequest("/api/v1/financial-transactions/", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function getRepairs(page = 1): Promise<PaginatedResponse<RepairRequest>> {
  return apiRequest(pagePath("repairs", page));
}

export type RepairInput = Pick<RepairRequest, "product" | "problem_description"> &
  Partial<Pick<RepairRequest, "contact" | "warranty" | "status" | "diagnosis" | "resolution" | "assigned_to">>;

export function createRepair(input: RepairInput): Promise<RepairRequest> {
  return apiRequest("/api/v1/repairs/", { method: "POST", body: JSON.stringify(input) });
}

export function updateRepair(id: number, input: Partial<RepairInput>): Promise<RepairRequest> {
  return apiRequest(`/api/v1/repairs/${id}/`, { method: "PATCH", body: JSON.stringify(input) });
}

export function getWarranties(page = 1): Promise<PaginatedResponse<Warranty>> {
  return apiRequest(pagePath("warranties", page));
}

export function createWarranty(input: Omit<Warranty, "id" | "order_number" | "product_name">): Promise<Warranty> {
  return apiRequest("/api/v1/warranties/", { method: "POST", body: JSON.stringify(input) });
}

export function getContacts(page = 1): Promise<PaginatedResponse<Contact>> {
  return apiRequest(pagePath("contacts", page));
}

export function getOrganizations(page = 1): Promise<PaginatedResponse<Organization>> {
  return apiRequest(pagePath("organizations", page));
}

export function createOrganization(input: Omit<Organization, "id">): Promise<Organization> {
  return apiRequest("/api/v1/organizations/", { method: "POST", body: JSON.stringify(input) });
}

export function updateOrganization(id: number, input: Partial<Omit<Organization, "id">>): Promise<Organization> {
  return apiRequest(`/api/v1/organizations/${id}/`, { method: "PATCH", body: JSON.stringify(input) });
}

export function deleteOrganization(id: number): Promise<void> {
  return apiRequest(`/api/v1/organizations/${id}/`, { method: "DELETE" });
}

export function getCurrentBusiness(): Promise<CurrentProfile["business"]> {
  return apiRequest("/api/v1/business/current/");
}

export function getSalesReport(): Promise<{
  from: string;
  orders: Array<{ date: string; currency: string; count: number }>;
  payments: Array<{ date: string; currency: string; amount: string }>;
}> {
  return apiRequest("/api/v1/reports/sales/");
}

export function getNotifications(page = 1): Promise<PaginatedResponse<Notification>> {
  return apiRequest(pagePath("notifications", page));
}

export function markNotificationRead(id: number): Promise<Notification> {
  return apiRequest(`/api/v1/notifications/${id}/read/`, { method: "POST" });
}

export function getAuditLogs(page = 1): Promise<PaginatedResponse<{
  id: number;
  actor_username: string;
  action: string;
  entity_type: string;
  entity_id: string;
  changes: Record<string, unknown>;
  occurred_at: string;
}>> {
  return apiRequest(pagePath("audit-logs", page));
}

export function createEmployee(input: EmployeeInput): Promise<Employee> {
  return apiRequest<Employee>("/api/v1/employees/", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function updateEmployee(id: number, input: EmployeeUpdate): Promise<Employee> {
  return apiRequest<Employee>(`/api/v1/employees/${id}/`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export function deactivateEmployee(id: number): Promise<void> {
  return apiRequest<void>(`/api/v1/employees/${id}/`, { method: "DELETE" });
}

export function signOut() {
  sessionStorage.removeItem("access_token");
  sessionStorage.removeItem("refresh_token");
}
