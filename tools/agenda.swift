// Jarvis agenda helper: reads and creates Calendar events and Reminders via EventKit.
// Usage (dates are local "yyyy-MM-dd'T'HH:mm"; output is JSON on stdout):
//   agenda events <start> <end>
//   agenda add-event <title> <start> <end> [calendar]
//   agenda reminders <until>            (incomplete reminders due before <until>, plus undated)
//   agenda add-reminder <title> [due] [list]
import EventKit
import Foundation

let store = EKEventStore()
let fmt = DateFormatter()
fmt.locale = Locale(identifier: "en_US_POSIX")
fmt.timeZone = TimeZone.current
fmt.dateFormat = "yyyy-MM-dd'T'HH:mm"

func out(_ obj: Any) {
  let data = try! JSONSerialization.data(withJSONObject: obj, options: [])
  print(String(data: data, encoding: .utf8)!)
}
func fail(_ msg: String, _ code: Int32 = 1) -> Never {
  out(["error": msg]); exit(code)
}
func date(_ s: String) -> Date {
  guard let d = fmt.date(from: s) else { fail("bad date: \(s)") }
  return d
}
func access(_ type: EKEntityType) -> Bool {
  let sem = DispatchSemaphore(value: 0)
  var ok = false
  if #available(macOS 14.0, *) {
    if type == .event { store.requestFullAccessToEvents { g, _ in ok = g; sem.signal() } }
    else { store.requestFullAccessToReminders { g, _ in ok = g; sem.signal() } }
  } else {
    store.requestAccess(to: type) { g, _ in ok = g; sem.signal() }
  }
  _ = sem.wait(timeout: .now() + 60)
  return ok
}

let args = Array(CommandLine.arguments.dropFirst())
guard let cmd = args.first else { fail("missing command") }

switch cmd {
case "events":
  guard args.count >= 3 else { fail("usage: events <start> <end>") }
  guard access(.event) else { fail("no calendar permission", 2) }
  let pred = store.predicateForEvents(withStart: date(args[1]), end: date(args[2]), calendars: nil)
  var seen = Set<String>()
  var list: [[String: Any]] = []
  for ev in store.events(matching: pred).sorted(by: { $0.startDate < $1.startDate }) {
    let key = "\(ev.title ?? "")|\(ev.startDate!)"
    if seen.contains(key) { continue }
    seen.insert(key)
    list.append([
      "title": ev.title ?? "", "start": fmt.string(from: ev.startDate), "end": fmt.string(from: ev.endDate),
      "all_day": ev.isAllDay, "calendar": ev.calendar.title, "location": ev.location ?? "",
    ])
  }
  out(["events": list])
case "add-event":
  guard args.count >= 4 else { fail("usage: add-event <title> <start> <end> [calendar]") }
  guard access(.event) else { fail("no calendar permission", 2) }
  let ev = EKEvent(eventStore: store)
  ev.title = args[1]
  ev.startDate = date(args[2])
  ev.endDate = date(args[3])
  var cal = store.defaultCalendarForNewEvents
  if args.count >= 5, let named = store.calendars(for: .event).first(where: { $0.title.lowercased() == args[4].lowercased() && $0.allowsContentModifications }) { cal = named }
  guard let target = cal else { fail("no writable calendar") }
  ev.calendar = target
  do { try store.save(ev, span: .thisEvent) } catch { fail("save failed: \(error.localizedDescription)") }
  out(["created": ["title": ev.title ?? "", "start": fmt.string(from: ev.startDate), "calendar": target.title]])
case "reminders":
  guard args.count >= 2 else { fail("usage: reminders <until>") }
  guard access(.reminder) else { fail("no reminders permission", 2) }
  let until = date(args[1])
  let sem = DispatchSemaphore(value: 0)
  var items: [[String: Any]] = []
  store.fetchReminders(matching: store.predicateForIncompleteReminders(withDueDateStarting: nil, ending: nil, calendars: nil)) { rems in
    for r in rems ?? [] {
      var due = ""
      if let comps = r.dueDateComponents, let d = Calendar.current.date(from: comps) {
        if d > until { continue }
        due = fmt.string(from: d)
      }
      items.append(["title": r.title ?? "", "due": due, "list": r.calendar.title])
    }
    sem.signal()
  }
  _ = sem.wait(timeout: .now() + 30)
  items.sort { ($0["due"] as! String) < ($1["due"] as! String) }
  out(["reminders": items])
case "add-reminder":
  guard args.count >= 2 else { fail("usage: add-reminder <title> [due] [list]") }
  guard access(.reminder) else { fail("no reminders permission", 2) }
  let r = EKReminder(eventStore: store)
  r.title = args[1]
  var dueText = ""
  if args.count >= 3, !args[2].isEmpty {
    let d = date(args[2])
    r.dueDateComponents = Calendar.current.dateComponents([.year, .month, .day, .hour, .minute], from: d)
    r.addAlarm(EKAlarm(absoluteDate: d))
    dueText = fmt.string(from: d)
  }
  var cal = store.defaultCalendarForNewReminders()
  if args.count >= 4, let named = store.calendars(for: .reminder).first(where: { $0.title.lowercased() == args[3].lowercased() }) { cal = named }
  guard let target = cal else { fail("no reminders list") }
  r.calendar = target
  do { try store.save(r, commit: true) } catch { fail("save failed: \(error.localizedDescription)") }
  out(["created": ["title": r.title ?? "", "due": dueText, "list": target.title]])
case "delete-test":
  // Test cleanup only (not exposed as a tool): removes items titled exactly <title>.
  guard args.count >= 2 else { fail("usage: delete-test <title>") }
  var removed = 0
  if access(.event) {
    let s = Date().addingTimeInterval(-86400 * 2), e = Date().addingTimeInterval(86400 * 30)
    for ev in store.events(matching: store.predicateForEvents(withStart: s, end: e, calendars: nil)) where ev.title == args[1] {
      try? store.remove(ev, span: .thisEvent); removed += 1
    }
  }
  if access(.reminder) {
    let sem = DispatchSemaphore(value: 0)
    store.fetchReminders(matching: store.predicateForReminders(in: nil)) { rems in
      for r in rems ?? [] where r.title == args[1] { try? store.remove(r, commit: true); removed += 1 }
      sem.signal()
    }
    _ = sem.wait(timeout: .now() + 30)
  }
  out(["removed": removed])
default:
  fail("unknown command \(cmd)")
}
