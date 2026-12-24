"""Fixed B2 reader for Calc's Windows MSAA / IAccessible2 bridge.

Loaded only in the disposable Calc check if UIA exposes no grid. The COM
declarations use the leading methods in the Linux Foundation IA2 IDLs.
"""

BRIDGE = r"""
function Read-CalcTable {
if (-not ('JarvisCalcReader' -as [type])) {
    try {
        Add-Type -ReferencedAssemblies Accessibility -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Runtime.CompilerServices;
using Accessibility;

public static class JarvisCalcReader {
    [DllImport("oleacc.dll")]
    static extern int AccessibleObjectFromWindow(IntPtr hwnd, uint id, ref Guid iid,
        [MarshalAs(UnmanagedType.Interface)] out IAccessible root);
    [DllImport("oleacc.dll")]
    static extern int AccessibleChildren(IAccessible parent, int first, int count,
        [Out, MarshalAs(UnmanagedType.LPArray, SizeParamIndex=2)] object[] children, out int fetched);
    [DllImport("oleacc.dll")]
    static extern int WindowFromAccessibleObject(IAccessible item, out IntPtr hwnd);
    [DllImport("user32.dll")]
    static extern IntPtr GetAncestor(IntPtr hwnd, uint flag);
    [DllImport("user32.dll")]
    static extern uint GetWindowThreadProcessId(IntPtr hwnd, out int pid);

    [ComImport, Guid("6d5140c1-7436-11ce-8034-00aa006009fa"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Services {
        [return: MarshalAs(UnmanagedType.IUnknown)]
        object QueryService(ref Guid service, ref Guid iid);
    }
    [ComImport, Guid("6167f295-06f0-4cdd-a1fa-02e25153d869"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Table2 {
        [return: MarshalAs(UnmanagedType.IUnknown)]
        object CellAt(int row, int col);
    }
    [ComImport, Guid("24fd2ffb-3aad-4a08-8335-a3ad89c0fb4b"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface CellText {
        // Unused leading slots in AccessibleText.idl, in ABI order.
        void AddSelection(); void Attributes(); void CaretOffset(); void CharacterExtents();
        void NSelections(); void OffsetAtPoint(); void Selection();
        [return: MarshalAs(UnmanagedType.BStr)]
        string Text(int start, int end);
    }
    static object Service(IAccessible node, Type type) {
        Guid msaa = typeof(IAccessible).GUID, iid = type.GUID;
        return ((Services)node).QueryService(ref msaa, ref iid);
    }
    static bool Visible(IAccessible node) {
        // Reject unavailable, invisible, offscreen or protected controls.
        return (Convert.ToInt32(node.get_accState(0)) & 0x20018001) == 0;
    }
    static bool Owned(IAccessible node, IntPtr target, int pid) {
        IntPtr hwnd;
        int actual;
        return WindowFromAccessibleObject(node, out hwnd) == 0 && hwnd != IntPtr.Zero
            && GetAncestor(hwnd, 2) == target && GetWindowThreadProcessId(hwnd, out actual) != 0
            && actual == pid;
    }
    static int[] Bounds(IAccessible node) {
        int x,y,w,h;
        node.accLocation(out x,out y,out w,out h,0);
        return new int[] {x,y,w,h};
    }
    static IAccessible heldTable, heldCell;
    public static int Read(IntPtr hwnd, int pid, out int[][] result) {
        result = null;
        IAccessible root;
        Guid iid = typeof(IAccessible).GUID;
        if (AccessibleObjectFromWindow(hwnd, 0xfffffffc, ref iid, out root) != 0 || root == null) return 19;
        var queue = new Queue<IAccessible>();
        queue.Enqueue(root);
        IAccessible sheet = null;
        int remaining = 500;
        while (queue.Count > 0) {
            var node = queue.Dequeue();
            if (!Visible(node)) continue;
            int role = Convert.ToInt32(node.get_accRole(0));
            if (role == 24) {
                if (!Owned(node,hwnd,pid)) return 11;
                if (sheet != null) return 12;
                sheet = node;
                continue;
            }
            int count = node.accChildCount;
            if (count == 0) continue;
            if (count < 0 || count > remaining) return 15;
            remaining -= count;
            object[] children = new object[count];
            int fetched;
            if (AccessibleChildren(node,0,count,children,out fetched) != 0 || fetched != count) return 20;
            foreach (var child in children)
                if (child is IAccessible) queue.Enqueue((IAccessible)child);
        }
        if (sheet == null) return 21;
        IAccessible cell;
        try { cell = (IAccessible)((Table2)Service(sheet,typeof(Table2))).CellAt(1,1); }
        catch (COMException) { return 22; }
        if (cell == null || !Visible(cell) || !Owned(cell,hwnd,pid)
            || Convert.ToInt32(cell.get_accRole(0)) != 29 || cell.get_accName(0) != "B2") return 13;
        string value;
        try { value = cell.get_accValue(0); }
        catch (COMException) { value = null; }
        if (String.IsNullOrEmpty(value)) {
            try { value = ((CellText)Service(cell,typeof(CellText))).Text(0,-1); }
            catch (COMException) { return 16; }
        }
        if (value != "42") return 13;
        if (heldTable != null && (!Object.ReferenceEquals(heldTable,sheet)
            || !Object.ReferenceEquals(heldCell,cell))) return 11;
        heldTable = sheet; heldCell = cell;
        result = new int[][] {Bounds(sheet), Bounds(cell),
            new int[] {-24, RuntimeHelpers.GetHashCode(sheet)},
            new int[] {-29, RuntimeHelpers.GetHashCode(cell)}};
        return 0;
    }
}
'@
    } catch { exit 19 }
}
$result = $null
$code = [JarvisCalcReader]::Read([IntPtr]$window, $owner, [ref]$result)
if ($code -ne 0) { exit $code }
@{window=@(Bounds $root); grid=$result[0]; cell=$result[1];
  gridId=$result[2]; cellId=$result[3]} | ConvertTo-Json -Compress
}
"""
