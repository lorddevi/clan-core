import { createContext, JSX, useContext } from "solid-js";
import { API } from "@/api/API";

type Methods = keyof API;
type Body<Method extends Methods> = API[Method]["arguments"];
type Response<Method extends Methods> = API[Method]["return"];

export interface ApiClient {
  get<Method extends Methods>(
    url: Method,
    opts: { signal?: AbortSignal },
  ): Promise<Response<Method>>;
  post<Method extends Methods>(
    url: Method,
    opts: { signal?: AbortSignal; body: Body<Method> },
  ): Promise<Response<Method>>;
}

const ApiClientContext = createContext<ApiClient>();

interface ApiClientProviderProps {
  client: ApiClient;
  children: JSX.Element;
}
export const ApiClientProvider = (props: ApiClientProviderProps) => {
  return (
    <ApiClientContext.Provider value={props.client}>
      {props.children}
    </ApiClientContext.Provider>
  );
};

export const useApiClient = () => {
  const client = useContext(ApiClientContext);
  if (!client) {
    throw new Error("useApiClient must be used within an ApiClientProvider");
  }
  return client;
};
