import type { InjectionKey } from "vue";

import type { ApiClient } from "./client";

export const apiClientKey: InjectionKey<ApiClient> = Symbol("apiClient");
