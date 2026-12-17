// SPDX-License-Identifier: CPAL-1.0
//
// The contents of this file are subject to the Common Public Attribution License Version
// 1.0 (the “License”); you may not use this file except in compliance with the License.
// You may obtain a copy of the License at https://opensource.org/license/CPAL-1.0. The
// License is based on the Mozilla Public License Version 1.1 but Sections 14 and 15 have
// been added to cover use of software over a computer network and provide for limited
// attribution for the Original Developer. In addition, Exhibit A has been modified to be
// consistent with Exhibit B.
// Software distributed under the License is distributed on an “AS IS” basis, WITHOUT
// WARRANTY OF ANY KIND, either express or implied. See the License for the specific
// language governing rights and limitations under the License.
// The Original Code is Miai Riichi Viewer.
// The Initial Developer of the Original Code is nanomena.
// All portions of the code written by nanomena are Copyright (c) 2026 nanomena. All Rights
// Reserved.
// The packaged helper runs from the staging directory, outside both program
// trees. It holds a handle to this exact Electron instance until Windows
// releases its executable. No command interpreter or user paths in a script.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <wchar.h>
#include <stdio.h>

int wmain(int argc, wchar_t **argv) {
    if (argc != 6) return 1;
    const wchar_t *live = argv[2], *next = argv[3], *backup = argv[4];
    HANDLE owner = OpenProcess(SYNCHRONIZE, FALSE, wcstoul(argv[1], NULL, 10));
    if (!owner) return 1;
    DWORD sent;
    if (!WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), "R", 1, &sent, NULL) || sent != 1) return 1;
    if (WaitForSingleObject(owner, INFINITE) != WAIT_OBJECT_0) return 1;
    CloseHandle(owner);

    DWORD error;
    if (!MoveFileW(live, backup)) {
        error = GetLastError();
    } else {
        if (MoveFileW(next, live)) return 0;
        error = GetLastError();
        if (!MoveFileW(backup, live)) error = GetLastError();
    }
    FILE *log = _wfopen(argv[5], L"wb");
    if (log) {
        fprintf(log, "Windows update failed (%lu)\n", (unsigned long)error);
        fclose(log);
    }
    return 1;
}
