frappe.ui.form.on("Drift Report", {
	refresh(frm) {
		frm.disable_save();
		frm.page.set_indicator(__(frm.doc.status), frm.doc.status === "Clean" ? "green" : "red");
		frm.get_field("changes_html").$wrapper.html(render_changes(frm.doc));

		frm.add_custom_button(__("Check Again"), () =>
			frappe
				.xcall("drift_checker.api.run_check", {
					compare_with: frm.doc.compared_with,
					snapshot: frm.doc.snapshot,
				})
				.then((name) => frappe.set_route("Form", "Drift Report", name))
		);
		if (frm.doc.items?.some((row) => row.change_type !== "Deleted")) {
			frm.add_custom_button(__("Export to App"), () => export_to_app(frm));
		}
		if (frm.doc.compared_with === "Baseline" && frm.doc.total_changes) {
			frm.add_custom_button(__("Accept as New Baseline"), () =>
				frappe.confirm(
					__("Approve these {0} changes? Later checks will no longer report them.", [
						frm.doc.total_changes,
					]),
					() =>
						frappe
							.xcall("drift_checker.api.accept_as_baseline", { report: frm.doc.name })
							.then(() =>
								frappe.show_alert({ message: __("New baseline saved"), indicator: "green" })
							)
				)
			);
		}
	},
});

const esc = (value) => frappe.utils.escape_html(String(value ?? ""));

async function export_to_app(frm) {
	const { enabled, apps, site } = await frappe.xcall("drift_checker.api.get_export_options");
	if (!enabled) {
		frappe.msgprint({
			title: __("Export is turned off"),
			message: `${__("Exporting changes app files on the server. To allow it, run:")}
				<pre>bench --site ${esc(site)} set-config drift_checker_allow_export 1</pre>`,
		});
		return;
	}
	if (!apps.length) {
		frappe.msgprint(__("Install your own custom app on this site first. Changes are exported to its files."));
		return;
	}
	const dialog = new frappe.ui.Dialog({
		title: __("Export to App"),
		fields: [
			{
				fieldname: "app",
				fieldtype: "Select",
				label: __("App"),
				options: apps,
				default: apps.length === 1 ? apps[0] : "",
				reqd: 1,
				description: __("Changes are saved to this app's files. You then commit them to Git."),
			},
			{
				fieldname: "rows",
				fieldtype: "MultiCheck",
				label: __("Changes"),
				columns: 1,
				options: frm.doc.items
					.filter((row) => row.change_type !== "Deleted")
					.map((row) => ({
						label: `${esc(row.customization)} (${esc(row.customization_type)})`,
						value: row.name,
						checked: !row.exported_to,
					})),
			},
		],
		primary_action_label: __("Export"),
		async primary_action({ app, rows }) {
			if (!rows?.length) {
				frappe.msgprint(__("Choose at least one change."));
				return;
			}
			const { files } = await frappe.xcall("drift_checker.api.export_to_app", {
				report: frm.doc.name,
				rows,
				app,
			});
			dialog.hide();
			await frm.reload_doc();
			const paths = files.map((file) => file.replace(`apps/${app}/`, "")).join(" ");
			frappe.msgprint({
				title: __("Exported to {0}", [app]),
				indicator: "green",
				message: `${__("Review the files, then commit them:")}
					<pre>cd apps/${esc(app)}\ngit add ${esc(paths)}\ngit diff --cached\ngit commit -m "chore: export customizations from ${esc(site)}"</pre>`,
			});
		},
	});
	dialog.show();
}

function render_changes(doc) {
	if (!doc.items?.length) {
		return `<p class="text-muted">${__("No differences found.")}</p>`;
	}
	const colors = { Added: "green", Changed: "orange", Deleted: "red" };
	const summary = Object.keys(colors)
		.map(
			(type) =>
				`<span class="indicator-pill ${colors[type]}" style="margin-right:8px">${
					doc[type.toLowerCase()] || 0
				} ${__(type)}</span>`
		)
		.join("");
	const items = doc.items
		.map((row) => {
			const when = row.changed_on ? frappe.datetime.str_to_user(row.changed_on) : __("time unknown");
			return `<details style="border:1px solid var(--border-color);border-radius:8px;margin-top:10px;padding:10px 14px">
				<summary style="cursor:pointer">
					<span class="indicator-pill ${colors[row.change_type]}">${__(row.change_type)}</span>
					<b style="margin:0 6px">${esc(row.customization)}</b>
					<span class="text-muted">${esc(row.customization_type)}${
						row.affects ? ` · ${esc(row.affects)}` : ""
					} · ${esc(row.changed_by || __("unknown user"))}, ${esc(when)}</span>
					${row.exported_to ? `<span class="indicator-pill blue">${__("Exported to {0}", [esc(row.exported_to)])}</span>` : ""}
				</summary>${render_fields(JSON.parse(row.details || "[]"))}</details>`;
		})
		.join("");
	return `<div>${summary}</div>${items}`;
}

function render_fields(fields) {
	const rows = fields
		.map((change) => {
			const cells = change.diff
				? `<td colspan="2"><pre style="margin:0;white-space:pre-wrap">${change.diff
						.map((line) => {
							const color = line.startsWith("+")
								? "var(--green-600)"
								: line.startsWith("-")
									? "var(--red-600)"
									: "var(--text-muted)";
							return `<span style="color:${color}">${esc(line)}</span>`;
						})
						.join("\n")}</pre></td>`
				: `<td>${esc(change.old) || "–"}</td><td>${esc(change.new) || "–"}</td>`;
			return `<tr><td><code>${esc(change.field)}</code></td>${cells}</tr>`;
		})
		.join("");
	return `<table class="table table-bordered" style="margin:12px 0 0;table-layout:fixed;word-break:break-word">
		<thead><tr><th style="width:22%">${__("Field")}</th><th>${__("Before")}</th><th>${__("Now")}</th></tr></thead>
		<tbody>${rows}</tbody></table>`;
}
