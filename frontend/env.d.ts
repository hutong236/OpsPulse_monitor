/// <reference types="vite/client" />

import "vue-router";

declare module "vue-router" {
  interface RouteMeta {
    requiresAuth?: boolean;
    permission?: string;
    scope?: string;
    title?: string;
    delivered?: boolean;
  }
}
