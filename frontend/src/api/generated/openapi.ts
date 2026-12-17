/**
 * 由 frontend/scripts/generate-openapi-types.mjs 从 backend/openapi/openapi.json 生成。
 * 不要手改。校验命令：npm run check:types
 */

export type paths = {
    readonly "/health/live": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Live */
        readonly get: operations["health_live"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/health/ready": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Ready */
        readonly get: operations["health_ready"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
};
export type webhooks = Record<string, never>;
export type components = {
    schemas: {
        /** HealthLive */
        readonly HealthLive: {
            /**
             * Status
             * @constant
             */
            readonly status: "ok";
        };
        /** HealthReady */
        readonly HealthReady: {
            readonly checks: components["schemas"]["ReadyChecks"];
            /**
             * Status
             * @enum {string}
             */
            readonly status: "ok" | "unavailable";
        };
        /** ReadyChecks */
        readonly ReadyChecks: {
            /**
             * Database
             * @enum {string}
             */
            readonly database: "ok" | "down";
            /**
             * Schema State
             * @enum {string}
             */
            readonly schema_state: "ok" | "incompatible" | "unknown";
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
};
export type $defs = Record<string, never>;
export interface operations {
    readonly health_live: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HealthLive"];
                };
            };
        };
    };
    readonly health_ready: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description 数据库与 schema 可用 */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HealthReady"];
                };
            };
            /** @description 数据库或 schema 不可用 */
            readonly 503: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HealthReady"];
                };
            };
        };
    };
}
