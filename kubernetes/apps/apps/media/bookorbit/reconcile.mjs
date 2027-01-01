import { createHash } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { join } from 'node:path';

const { FOLDER_SERIES_REGEX_METADATA } = createRequire('/app/package.json')('@bookorbit/types');

const baseUrl = new URL(process.env.BOOKORBIT_API_URL ?? 'http://bookorbit.media.svc.cluster.local:3000');
const mangabakaUrl = new URL(process.env.MANGABAKA_URL ?? 'http://127.0.0.1:8080').href;
const bootstrap = {
  username: process.env.BOOTSTRAP_USERNAME,
  name: process.env.BOOTSTRAP_NAME,
  email: process.env.BOOTSTRAP_EMAIL,
  password: process.env.BOOTSTRAP_PASSWORD,
};
const required = [
  ...Object.values(bootstrap),
  process.env.SETUP_BOOTSTRAP_TOKEN,
  process.env.OIDC_ISSUER_URI,
  process.env.OIDC_CLIENT_ID,
  process.env.OIDC_CLIENT_SECRET,
  process.env.PROWLARR_URL,
  process.env.PROWLARR_API_KEY,
  process.env.SABNZBD_URL,
  process.env.SABNZBD_API_KEY,
  process.env.BOOKORBIT_PLUGIN_ROOT,
  process.env.HARDCOVER_API_KEY,
  process.env.HARDCOVER_BOOKORBIT_USERNAME,
  process.env.COMICVINE_API_KEY,
  process.env.SMTP_HOST,
  process.env.SMTP_PORT,
  process.env.SMTP_FROM_ADDRESS,
  process.env.SMTP_USERNAME,
  process.env.SMTP_PASSWORD,
];
if (required.some((value) => !value)) throw new Error('Required reconciliation configuration is missing');

const adminPermissions = [
  'library_download',
  'library_upload',
  'library_edit_metadata',
  'library_delete_books',
  'book_dock_access',
  'book_request_access',
  'podcast_manage_feeds',
  'podcast_download',
  'podcast_edit_metadata',
  'podcast_manage_retention',
  'podcast_purge',
  'kobo_sync',
  'koreader_sync',
  'hardcover_sync',
  'readwise_sync',
  'storygraph_sync',
  'opds_access',
  'email_send',
  'manage_email',
  'manage_libraries',
  'manage_metadata_config',
  'manage_icons',
  'manage_app_settings',
  'manage_book_dock',
  'manage_book_requests',
  'book_request_auto_approve',
  'book_request_self_fulfill',
  'manage_users',
  'view_user_activity',
  'view_audit_log',
  'notification_access',
];
const userPermissions = ['library_download', 'opds_access', 'email_send'];
const desiredMappings = new Map([
  ...adminPermissions.map((permission) => [`bookorbit-admin:${permission}`, permission]),
  ...userPermissions.map((permission) => [`bookorbit-user:${permission}`, permission]),
]);

async function request(
  path,
  { method = 'GET', token, headers = {}, body, expected = [200], expectJson = true } = {},
) {
  const multipart = body instanceof FormData;
  let response;
  try {
    response = await fetch(new URL(`/api/v1${path}`, baseUrl), {
      method,
      headers: {
        ...(body === undefined || multipart ? {} : { 'content-type': 'application/json' }),
        ...(token ? { authorization: `Bearer ${token}` } : {}),
        ...headers,
      },
      body: body === undefined ? undefined : multipart ? body : JSON.stringify(body),
      signal: AbortSignal.timeout(20_000),
    });
  } catch {
    throw new Error(`BookOrbit API request failed (${method} ${path})`);
  }
  if (!expected.includes(response.status)) {
    throw new Error(`BookOrbit API returned HTTP ${response.status} (${method} ${path})`);
  }
  if (response.status === 204 || !expectJson) return undefined;
  try {
    return await response.json();
  } catch {
    throw new Error(`BookOrbit API returned invalid JSON (${method} ${path})`);
  }
}

async function waitForHealth() {
  for (let attempt = 0; attempt < 60; attempt += 1) {
    try {
      const response = await fetch(new URL('/api/v1/health', baseUrl), { signal: AbortSignal.timeout(5_000) });
      if (response.ok) return;
    } catch {}
    await new Promise((resolve) => setTimeout(resolve, 5_000));
  }
  throw new Error('BookOrbit health endpoint did not become ready');
}

async function ensureBootstrap() {
  const status = await request('/auth/setup-status');
  if (!status.needsSetup) return;
  try {
    await request('/auth/setup', {
      method: 'POST',
      headers: { 'x-setup-token': process.env.SETUP_BOOTSTRAP_TOKEN },
      body: bootstrap,
      expected: [201],
    });
  } catch (error) {
    const afterRace = await request('/auth/setup-status');
    if (afterRace.needsSetup) throw error;
  }
}

async function authenticate() {
  const result = await request('/auth/login', {
    method: 'POST',
    body: { username: bootstrap.username, password: bootstrap.password },
  });
  if (!result.accessToken) throw new Error('BookOrbit local API login returned no access token');
  return result.accessToken;
}

async function reconcileProvider(token) {
  const slug = 'authentik';
  const providers = await request('/app-settings/oidc/providers', { token });
  const provider = {
    displayName: 'Authentik',
    iconUrl: 'https://raw.githubusercontent.com/homarr-labs/dashboard-icons/main/svg/authentik.svg',
    enabled: true,
    issuerUri: process.env.OIDC_ISSUER_URI,
    clientId: process.env.OIDC_CLIENT_ID,
    clientSecret: process.env.OIDC_CLIENT_SECRET,
    scopes: 'openid email profile bookorbit',
    claimMapping: {
      username: 'preferred_username',
      name: 'name',
      email: 'email',
      groups: 'groups',
    },
    autoProvision: {
      enabled: true,
      allowLocalLinking: true,
      defaultPermissionNames: [],
    },
  };
  const existing = providers.find((entry) => entry.slug === slug);
  if (existing) {
    await request(`/app-settings/oidc/providers/${slug}`, { method: 'PUT', token, body: provider });
  } else {
    await request('/app-settings/oidc/providers', {
      method: 'POST',
      token,
      body: { slug, ...provider },
      expected: [201],
    });
  }

  const mappingsPath = `/app-settings/oidc/providers/${slug}/group-mappings`;
  const existingMappings = await request(mappingsPath, { token });
  const mappingsByClaim = new Map(existingMappings.map((mapping) => [mapping.oidcGroupClaim, mapping]));
  for (const [oidcGroupClaim, permissionName] of desiredMappings) {
    const mapping = mappingsByClaim.get(oidcGroupClaim);
    if (!mapping) {
      await request(mappingsPath, {
        method: 'POST',
        token,
        body: { oidcGroupClaim, permissionName },
        expected: [201],
      });
    } else if (mapping.permissionName !== permissionName) {
      await request(`${mappingsPath}/${mapping.id}`, {
        method: 'PUT',
        token,
        body: { permissionName },
      });
    }
  }
  for (const mapping of existingMappings) {
    if (mapping.oidcGroupClaim.startsWith('bookorbit-admin:') || mapping.oidcGroupClaim.startsWith('bookorbit-user:')) {
      if (!desiredMappings.has(mapping.oidcGroupClaim)) {
        await request(`${mappingsPath}/${mapping.id}`, { method: 'DELETE', token, expected: [204] });
      }
    }
  }
}

async function ensureLibraries(token) {
  const libraries = await request('/libraries', { token });
  const comicsMetadataPrecedence = ['folderStructure', 'regex', 'embedded', 'nfoFile', 'opfFile', 'sidecar'];
  const regexMetadataPrecedence = ['folderStructure', 'embedded', 'nfoFile', 'opfFile', 'sidecar', 'regex'];
  const desired = [
    { name: 'Comics', icon: 'book-open', path: '/nas/library/comics', organizationMode: 'book_per_file', folderSeries: true, metadataPrecedence: comicsMetadataPrecedence },
    { name: 'Manga', icon: 'book-open', path: '/nas/library/manga', organizationMode: 'book_per_file', folderSeries: true },
    { name: 'Books', icon: 'book', path: '/nas/library/books', organizationMode: 'book_per_folder', folderSeries: false },
  ];
  const autoScanCronExpression = '0 0 * * *';
  const managed = [];
  for (const { name, icon, path, organizationMode, folderSeries, metadataPrecedence } of desired) {
    let existing = libraries.find((library) => library.name.toLowerCase() === name.toLowerCase());
    if (!existing) {
      managed.push(await request('/libraries', {
        method: 'POST',
        token,
        body: {
          name,
          icon,
          folders: [path],
          organizationMode,
          watch: false,
          autoScanCronExpression,
          ...(folderSeries ? {
            metadataPrecedence: metadataPrecedence ?? regexMetadataPrecedence,
            regexMetadata: FOLDER_SERIES_REGEX_METADATA,
          } : {}),
        },
        expected: [201],
      }));
      continue;
    }
    const folders = (existing.folders ?? []).map((folder) => folder.path);
    if (folders.length !== 1 || folders[0] !== path || existing.organizationMode !== organizationMode) {
      throw new Error(`An existing ${name} library has a different folder or organization mode; refusing to modify it`);
    }
    const patch = {};
    if (existing.autoScanCronExpression !== autoScanCronExpression) {
      patch.autoScanCronExpression = autoScanCronExpression;
    }
    if (folderSeries) {
      const currentPrecedence = existing.metadataPrecedence ?? [];
      if (metadataPrecedence) {
        if (
          currentPrecedence.length !== metadataPrecedence.length
          || currentPrecedence.some((entry, index) => entry !== metadataPrecedence[index])
        ) {
          patch.metadataPrecedence = metadataPrecedence;
        }
      } else if (!currentPrecedence.includes('regex')) {
        patch.metadataPrecedence = regexMetadataPrecedence;
      }
      if (existing.regexMetadata?.preset !== 'folder_series') {
        patch.regexMetadata = FOLDER_SERIES_REGEX_METADATA;
      }
    }
    if (Object.keys(patch).length > 0) {
      existing = await request(`/libraries/${existing.id}`, {
        method: 'PATCH',
        token,
        body: patch,
      });
    }
    managed.push(existing);
  }
  const managedIds = new Set(managed.map((library) => library.id));
  for (const library of libraries) {
    if (!managedIds.has(library.id)) {
      await request(`/libraries/${library.id}`, { method: 'DELETE', token, expected: [204] });
    }
  }
  return managed;
}

async function reconcileDefaultLibraryAccess(token, libraries) {
  const desiredIds = libraries.map((library) => library.id).sort((a, b) => a - b);
  const defaults = await request('/app-settings/default-library-access', { token });
  const currentIds = [...(defaults.libraryIds ?? [])].sort((a, b) => a - b);
  if (
    currentIds.length !== desiredIds.length
    || currentIds.some((id, index) => id !== desiredIds[index])
  ) {
    await request('/app-settings/default-library-access', {
      method: 'PUT',
      token,
      body: { libraryIds: desiredIds },
    });
  }
}

async function reconcileLibraryAccess(token, library) {
  const accessPath = `/libraries/${library.id}/access`;
  const access = await request(accessPath, { token });
  const accessByUser = new Map(access.map((entry) => [entry.userId, entry.accessLevel]));
  const pageSize = 100;
  for (let page = 0; ; page += 1) {
    const result = await request(`/users?page=${page}&pageSize=${pageSize}&provisioningMethod=oidc`, { token });
    for (const user of result.users) {
      const level = !user.active
        ? undefined
        : user.permissions.includes('manage_libraries')
          ? 'editor'
          : user.permissions.includes('library_download')
            ? 'viewer'
            : undefined;
      const current = accessByUser.get(user.id);
      if (!level && current) {
        await request(`${accessPath}/${user.id}`, { method: 'DELETE', token, expected: [204] });
      } else if (level && level !== current) {
        await request(accessPath, {
          method: 'POST',
          token,
          body: { userId: user.id, accessLevel: level },
          expected: [201],
          expectJson: false,
        });
      }
    }
    if ((page * pageSize) + result.users.length >= result.total) break;
  }
}

async function reconcileProwlarr(token) {
  const path = '/admin/request-indexer-managers';
  const { managers } = await request(path, { token });
  const configuration = {
    name: 'Prowlarr',
    enabled: true,
    baseUrl: process.env.PROWLARR_URL,
    credential: process.env.PROWLARR_API_KEY,
    allowPrivateAddress: true,
    syncNewIndexers: true,
  };
  const existing = managers.find((manager) => manager.name.toLowerCase() === 'prowlarr');
  const manager = existing
    ? await request(`${path}/${existing.id}`, { method: 'PUT', token, body: configuration })
    : await request(path, {
      method: 'POST',
      token,
      body: { type: 'prowlarr', ...configuration },
      expected: [201],
    });
  await request(`${path}/${manager.id}/sync`, { method: 'POST', token });
}

async function reconcileRequestDestinations(token, libraries) {
  const booksLibrary = libraries.find((library) => library.name.toLowerCase() === 'books');
  const booksFolder = booksLibrary?.folders?.[0];
  if (!booksLibrary || !booksFolder) {
    throw new Error('Books library folder is missing; cannot reconcile request destinations');
  }
  const destination = { libraryId: booksLibrary.id, folderId: booksFolder.id };
  await request('/admin/book-request-automation', {
    method: 'PUT',
    token,
    body: {
      destinations: {
        ebook: destination,
        audiobook: destination,
      },
    },
  });
}

async function reconcileSabnzbd(token) {
  const path = '/admin/download-clients';
  const { clients } = await request(path, { token });
  const configuration = {
    name: 'SABnzbd',
    enabled: true,
    priority: 1,
    baseUrl: process.env.SABNZBD_URL,
    password: process.env.SABNZBD_API_KEY,
    category: 'books',
    audiobookCategory: 'audiobooks',
    useHardlinks: false,
    allowPrivateAddress: true,
    pathMappings: [
      { remotePath: '/data/usenet/books', localPath: '/data/usenet/books' },
      { remotePath: '/data/usenet/audiobooks', localPath: '/data/usenet/audiobooks' },
    ],
  };
  const existing = clients.find((client) => client.name.toLowerCase() === 'sabnzbd');
  if (existing && existing.adapterType !== 'sabnzbd') {
    throw new Error('An existing SABnzbd client has a different adapter type; refusing to modify it');
  }
  const client = existing
    ? await request(`${path}/${existing.id}`, { method: 'PUT', token, body: configuration })
    : await request(path, {
      method: 'POST',
      token,
      body: { adapterType: 'sabnzbd', ...configuration },
      expected: [201],
    });
  const connection = await request(`${path}/${client.id}/test`, { method: 'POST', token });
  if (!connection.success) throw new Error('SABnzbd connection test failed');
}

async function reconcileOpenLibraryPlugins(token) {
  const revision = '7cfab2dd0779237a504ee06df07437c483e168b5';
  const desired = [
    {
      type: 'librivox',
      name: 'LibriVox',
      baseUrl: 'https://librivox.org',
      sha256: 'f73649a5e6da502ef2e9e2a4d0d6ec7d2b155feb1d9fe5069302cd3693727ac8',
    },
    {
      type: 'project-gutenberg',
      name: 'Project Gutenberg',
      baseUrl: 'https://www.gutenberg.org',
      sha256: 'd73e097dd582ad07af6abfe95af09fe1a98eeecd65020e17562b3d05e00a18c1',
    },
  ];
  const path = '/admin/request-indexers';
  const { adapters } = await request(`${path}/adapters`, { token });
  const { updates } = await request(`${path}/plugins/updates`, { token });
  for (const plugin of desired) {
    if (updates.find((update) => update.type === plugin.type)?.autoUpdate) {
      await request(`${path}/plugins/${plugin.type}/auto-update`, {
        method: 'PUT', token, body: { enabled: false },
      });
    }
    let installed;
    try {
      installed = await readFile(join(process.env.BOOKORBIT_PLUGIN_ROOT, plugin.type, 'index.mjs'));
    } catch (error) {
      if (error.code !== 'ENOENT') throw new Error(`Cannot read the installed ${plugin.name} plugin`);
    }
    const digest = installed ? createHash('sha256').update(installed).digest('hex') : undefined;
    if (digest !== plugin.sha256 || !adapters.some((adapter) => adapter.type === plugin.type)) {
      const url = `https://raw.githubusercontent.com/orbit-plugins/bookorbit-open-plugins/${revision}/indexers/${plugin.type}/index.mjs`;
      let source;
      try {
        const response = await fetch(url, { signal: AbortSignal.timeout(20_000), redirect: 'error' });
        if (!response.ok) throw new Error();
        source = await response.text();
      } catch {
        throw new Error(`Failed to fetch the pinned ${plugin.name} plugin`);
      }
      if (createHash('sha256').update(source).digest('hex') !== plugin.sha256) {
        throw new Error(`The pinned ${plugin.name} plugin failed its SHA-256 check`);
      }
      const upload = new FormData();
      upload.set('file', new Blob([source], { type: 'text/javascript' }), 'index.mjs');
      const result = await request(`${path}/plugins`, { method: 'POST', token, body: upload, expected: [201] });
      if (!result.active || result.type !== plugin.type) throw new Error(`The ${plugin.name} plugin did not activate`);
      await request(`${path}/plugins/${plugin.type}/auto-update`, {
        method: 'PUT', token, body: { enabled: false },
      });
    }
  }
  const { indexers } = await request(path, { token });
  for (const plugin of desired) {
    const existing = indexers.find((indexer) => indexer.name.toLowerCase() === plugin.name.toLowerCase());
    if (existing && existing.adapterType !== plugin.type) {
      throw new Error(`An existing ${plugin.name} indexer has a different adapter type; refusing to modify it`);
    }
    const configuration = { name: plugin.name, enabled: true, baseUrl: plugin.baseUrl, allowPrivateAddress: false };
    if (existing) {
      await request(`${path}/${existing.id}`, { method: 'PUT', token, body: configuration });
    } else {
      await request(path, {
        method: 'POST', token, body: { adapterType: plugin.type, ...configuration }, expected: [201],
      });
    }
  }
}

async function reconcileMetadataAndHardcover(token) {
  const user = await request('/auth/me', { token });
  if (user.username !== process.env.HARDCOVER_BOOKORBIT_USERNAME) {
    throw new Error('Hardcover target does not match the authenticated BookOrbit account; refusing to configure it');
  }
  const apiKey = process.env.HARDCOVER_API_KEY;
  const validation = await request('/hardcover/validate-token', {
    method: 'POST',
    token,
    body: { token: apiKey },
    expected: [201],
  });
  if (!validation.valid) throw new Error('Hardcover API token validation failed');
  await request('/metadata-preferences/providers', {
    method: 'PUT',
    token,
    body: {
      hardcover: { enabled: true, apiKey },
      kobo: { enabled: true, country: 'us', language: 'en' },
      audible: { enabled: true },
      audnexus: { enabled: true },
      librofm: { enabled: true },
      comicvine: { enabled: true, apiKey: process.env.COMICVINE_API_KEY },
      ranobedb: { enabled: true },
    },
  });
  await request('/hardcover/settings', {
    method: 'PATCH',
    token,
    body: {
      apiToken: apiKey,
      enabled: true,
      autoSyncOnStatusChange: true,
      autoSyncOnProgressUpdate: true,
      autoSyncOnRatingChange: true,
      privacySettingId: 1,
    },
  });
}

async function reconcileMangaBakaProvider(token) {
  const path = '/metadata-http-providers';
  const providers = await request(path, { token });
  let provider = providers.find((entry) => entry.key === 'mangabaka');
  if (!provider) {
    provider = await request(path, {
      method: 'POST',
      token,
      body: {
        baseUrl: mangabakaUrl,
        allowPrivateAddress: true,
      },
      expected: [201],
    });
  }
  const patch = {};
  if (provider.baseUrl !== mangabakaUrl) patch.baseUrl = mangabakaUrl;
  if (!provider.allowPrivateAddress) patch.allowPrivateAddress = true;
  if (!provider.enabled) patch.enabled = true;
  if (Object.keys(patch).length > 0) {
    await request(`${path}/${provider.id}`, {
      method: 'PATCH',
      token,
      body: patch,
    });
  }
}

async function reconcileLibraryMetadataPreferences(token, libraries) {
  const disabledField = { enabled: false, providers: [], mergeStrategy: 'fillMissing' };
  const comicsLibrary = libraries.find((library) => library.name.toLowerCase() === 'comics');
  if (comicsLibrary) {
    const comicField = { enabled: true, providers: ['comicvine'], mergeStrategy: 'overwriteIfProvided' };
    const comicFillField = { enabled: true, providers: ['comicvine'], mergeStrategy: 'fillMissing' };
    await request(`/metadata-preferences/libraries/${comicsLibrary.id}`, {
      method: 'PUT',
      token,
      expectJson: false,
      body: {
        overrides: {
          title: comicField,
          subtitle: disabledField,
          description: comicField,
          cover: comicFillField,
          audioCover: disabledField,
          authors: comicField,
          publisher: comicField,
          isbn: disabledField,
          publishedYear: comicField,
          originalPublishedYear: disabledField,
          language: disabledField,
          pageCount: comicField,
          communityRating: disabledField,
          seriesName: comicFillField,
          seriesIndex: comicFillField,
          genres: { enabled: true, providers: ['comicvine'], mergeStrategy: 'mergeExisting' },
          narrators: disabledField,
          duration: disabledField,
          abridged: disabledField,
        },
      },
    });
  }
  const mangaLibrary = libraries.find((library) => library.name.toLowerCase() === 'manga');
  if (mangaLibrary) {
    const mangaField = { enabled: true, providers: ['mangabaka'], mergeStrategy: 'overwriteIfProvided' };
    await request(`/metadata-preferences/libraries/${mangaLibrary.id}`, {
      method: 'PUT',
      token,
      expectJson: false,
      body: {
        overrides: {
          title: mangaField,
          subtitle: disabledField,
          description: mangaField,
          cover: disabledField,
          audioCover: disabledField,
          authors: mangaField,
          publisher: mangaField,
          isbn: disabledField,
          publishedYear: mangaField,
          originalPublishedYear: disabledField,
          language: mangaField,
          pageCount: disabledField,
          communityRating: mangaField,
          seriesName: mangaField,
          seriesIndex: mangaField,
          genres: { enabled: true, providers: ['mangabaka'], mergeStrategy: 'mergeExisting' },
          narrators: disabledField,
          duration: disabledField,
          abridged: disabledField,
        },
      },
    });
  }
}

async function reconcileEmail(token) {
  const path = '/email/providers';
  const providers = await request(path, { token });
  const configuration = {
    name: 'Purelymail',
    host: process.env.SMTP_HOST,
    port: Number(process.env.SMTP_PORT),
    username: process.env.SMTP_USERNAME,
    password: process.env.SMTP_PASSWORD,
    fromName: 'BookOrbit',
    fromAddress: process.env.SMTP_FROM_ADDRESS,
    auth: true,
    ssl: false,
    startTls: true,
    tlsRejectUnauthorized: true,
  };
  const existing = providers.find((provider) => provider.name === configuration.name);
  let provider = existing
    ? await request(`${path}/${existing.id}`, { method: 'PUT', token, body: configuration })
    : await request(path, { method: 'POST', token, body: configuration, expected: [201] });
  const connection = await request(`${path}/${provider.id}/test`, { method: 'POST', token });
  if (!connection.success) throw new Error('SMTP connection test failed');
  if (!provider.isShared) {
    provider = await request(`${path}/${provider.id}/share`, { method: 'PATCH', token });
  }
  if (!provider.isDefault) {
    provider = await request(`${path}/${provider.id}/default`, { method: 'PATCH', token });
  }
  if (!provider.isSystemProvider) {
    await request(`${path}/${provider.id}/system`, { method: 'PATCH', token });
  }
}

await waitForHealth();
await ensureBootstrap();
const accessToken = await authenticate();
await request('/app-settings/allow_registration', {
  method: 'PATCH',
  token: accessToken,
  body: { value: 'false' },
});
await reconcileProvider(accessToken);
const libraries = await ensureLibraries(accessToken);
await reconcileDefaultLibraryAccess(accessToken, libraries);
for (const library of libraries) await reconcileLibraryAccess(accessToken, library);
await reconcileRequestDestinations(accessToken, libraries);
await reconcileProwlarr(accessToken);
await reconcileSabnzbd(accessToken);
await reconcileOpenLibraryPlugins(accessToken);
await reconcileEmail(accessToken);
await reconcileMetadataAndHardcover(accessToken);
await reconcileMangaBakaProvider(accessToken);
await reconcileLibraryMetadataPreferences(accessToken, libraries);
console.log('BookOrbit OIDC, registration policy, authoritative libraries, library access, request destinations, Prowlarr, SABnzbd, pinned open-library plugins, SMTP, metadata providers, MangaBaka, library metadata overrides, and Hardcover reconciled');
