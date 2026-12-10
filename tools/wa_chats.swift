// Prints the WhatsApp chat list rows (accessibility values) as JSON lines.
// Usage: wa_chats   -> {"chats":[{"name":..., "summary":..., "unread":bool}]}
// Reads only what the WhatsApp window already shows; sends nothing.
import ApplicationServices
import AppKit
import Foundation

func attr(_ el: AXUIElement, _ name: String) -> AnyObject? {
  var v: CFTypeRef?
  return AXUIElementCopyAttributeValue(el, name as CFString, &v) == .success ? v : nil
}
func out(_ obj: Any) {
  let d = try! JSONSerialization.data(withJSONObject: obj, options: [])
  print(String(data: d, encoding: .utf8)!)
}
guard AXIsProcessTrusted() else { out(["error": "no accessibility permission"]); exit(2) }
guard let app = NSWorkspace.shared.runningApplications.first(where: { $0.bundleIdentifier == "net.whatsapp.WhatsApp" }) else {
  out(["error": "whatsapp not running"]); exit(3)
}
let root = AXUIElementCreateApplication(app.processIdentifier)
var chats: [[String: Any]] = []
var visited = 0
func walk(_ el: AXUIElement, _ inList: Bool, _ depth: Int) {
  visited += 1
  if visited > 4000 || depth > 30 { return }
  let ident = attr(el, "AXIdentifier") as? String ?? ""
  let here = inList || ident == "ChatListView_TableView"
  if here, (attr(el, kAXRoleAttribute) as? String) == "AXButton" {
    let value = attr(el, kAXValueAttribute) as? String ?? ""
    let name = attr(el, kAXDescriptionAttribute) as? String ?? ""
    var actions: CFArray?
    var unread = false
    if AXUIElementCopyActionNames(el, &actions) == .success, let names = actions as? [String] {
      // A read chat offers "mark as unread"; an unread chat offers "mark as read" instead.
      unread = !names.contains(where: { $0.contains("Não lida") || $0.contains("Unread") })
    }
    if value.lowercased().contains("não lida") || value.lowercased().contains("unread") { unread = true }
    if !value.isEmpty { chats.append(["name": name, "summary": value, "unread": unread]) }
    return
  }
  if let kids = attr(el, kAXChildrenAttribute) as? [AXUIElement] {
    for k in kids { walk(k, here, depth + 1) }
  }
}
if let windows = attr(root, kAXWindowsAttribute) as? [AXUIElement] {
  for w in windows { walk(w, false, 0) }
}
out(["chats": chats])
