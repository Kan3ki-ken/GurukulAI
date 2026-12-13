import { getStoredToken } from './auth';

export type GraphQLErrorItem = { message?: string };

type GraphQLResponse<T> = {
	data?: T;
	errors?: GraphQLErrorItem[];
};

export function getApiBaseUrl(): string {
	// Prefer explicit env; fall back to local API gateway.
	const fromEnv =
		typeof import.meta !== 'undefined'
			? ((import.meta as unknown as { env?: Record<string, string | undefined> }).env?.PUBLIC_API_URL ??
				undefined)
			: undefined;
	return (fromEnv || 'http://localhost:8000').replace(/\/$/, '');
}

export async function graphqlRequest<T>(
	query: string,
	variables?: Record<string, unknown>,
	token?: string | null
): Promise<T> {
	const authToken = token ?? getStoredToken();
	const res = await fetch(`${getApiBaseUrl()}/api/graphql`, {
		method: 'POST',
		headers: {
			'content-type': 'application/json',
			...(authToken ? { authorization: `Bearer ${authToken}` } : {})
		},
		body: JSON.stringify({ query, variables })
	});

	let payload: GraphQLResponse<T>;
	try {
		payload = (await res.json()) as GraphQLResponse<T>;
	} catch {
		throw new Error(`API request failed (${res.status})`);
	}

	if (!res.ok) {
		const msg = payload.errors?.[0]?.message || `API request failed (${res.status})`;
		throw new Error(msg);
	}

	if (payload.errors?.length) {
		throw new Error(payload.errors[0]?.message || 'Request failed');
	}

	if (!payload.data) {
		throw new Error('Empty response from API');
	}

	return payload.data;
}

export const LOGIN_MUTATION = `
	mutation Login($email: String!, $password: String!) {
		login(email: $email, password: $password) {
			accessToken
			tokenType
			user {
				id
				email
				fullName
				isActive
				isSuperuser
			}
		}
	}
`;

export const REGISTER_MUTATION = `
	mutation Register($email: String!, $password: String!, $fullName: String) {
		register(email: $email, password: $password, fullName: $fullName) {
			accessToken
			tokenType
			user {
				id
				email
				fullName
				isActive
				isSuperuser
			}
		}
	}
`;

export const ME_QUERY = `
	query Me {
		me {
			id
			email
			fullName
			isActive
			isSuperuser
		}
	}
`;

export type AuthPayloadResult = {
	accessToken: string;
	tokenType: string;
	user: {
		id: number;
		email: string;
		fullName?: string | null;
		isActive: boolean;
		isSuperuser: boolean;
	};
};

export type LoginMutationResult = {
	login: AuthPayloadResult;
};

export type RegisterMutationResult = {
	register: AuthPayloadResult;
};
