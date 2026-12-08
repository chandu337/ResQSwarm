/** Read-only Inventory and Regional Suppliers view. */

import type { ResQSwarmState } from "../hooks/useResQData";
import { EmptyState } from "../components/common/FeedbackStates";
import { ProvenanceBadge } from "../components/common/ProvenanceBadge";
import { StatusBadge } from "../components/common/StatusBadge";

export function Inventory({ data }: { data: ResQSwarmState }) {
  const supplierMap = new Map(data.suppliers.map((s) => [s.id, s]));
  const itemMap = new Map(data.inventory.items.map((i) => [i.id, i]));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-white">Inventory &amp; Suppliers</h2>
          <p className="text-sm text-slate-400">
            Regional depot readiness, available vs. reserved units, and low-stock
            thresholds.
          </p>
        </div>
        <ProvenanceBadge
          source="simulated_demo_data"
          customLabel="DEMONSTRATION INVENTORY"
        />
      </div>

      {/* Suppliers Grid */}
      {data.suppliers.length === 0 ? (
        <EmptyState
          title="No Suppliers Found"
          description="Regional supplier depots are loaded from backend repositories."
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-3">
          {data.suppliers.map((sup) => (
            <article
              key={sup.id}
              className="rounded-xl border border-slate-800 bg-slate-900/70 p-4"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-white">{sup.name}</h3>
                  <p className="text-xs text-slate-400">
                    {sup.region} · Node {sup.node_id}
                  </p>
                </div>
                <StatusBadge value={sup.status} />
              </div>
              <p className="mt-2 text-xs text-slate-300">
                Dispatch Code: <span className="font-mono">{sup.contact_code}</span>
              </p>
              <div className="mt-2">
                <ProvenanceBadge source={sup.provenance} />
              </div>
            </article>
          ))}
        </div>
      )}

      {/* Inventory Stock Table */}
      <section
        aria-labelledby="stock-table-heading"
        className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/70"
      >
        <div className="border-b border-slate-800 px-5 py-3.5">
          <h3 id="stock-table-heading" className="text-sm font-semibold text-white">
            Regional Stock Balances ({data.inventory.stocks.length})
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 bg-slate-950/60 text-slate-400">
              <tr>
                <th scope="col" className="px-4 py-3 font-semibold">Supplier</th>
                <th scope="col" className="px-4 py-3 font-semibold">Item / SKU</th>
                <th scope="col" className="px-4 py-3 font-semibold">Category</th>
                <th scope="col" className="px-4 py-3 text-right font-semibold">Available</th>
                <th scope="col" className="px-4 py-3 text-right font-semibold">Reserved</th>
                <th scope="col" className="px-4 py-3 text-right font-semibold">Total</th>
                <th scope="col" className="px-4 py-3 font-semibold">Stock Alert</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80 text-slate-200">
              {data.inventory.stocks.map((stock) => {
                const sup = supplierMap.get(stock.supplier_id);
                const item = itemMap.get(stock.item_id);
                const total = stock.quantity_available + stock.quantity_reserved;
                const isLow = stock.quantity_available <= stock.safety_buffer * 2;
                return (
                  <tr key={stock.id} className="hover:bg-slate-800/30">
                    <td className="px-4 py-3 font-medium text-white">
                      {sup?.name ?? stock.supplier_id}
                    </td>
                    <td className="px-4 py-3">
                      <span className="font-semibold">{item?.name ?? stock.sku}</span>
                      <span className="ml-1.5 font-mono text-[11px] text-slate-400">
                        {stock.sku}
                      </span>
                    </td>
                    <td className="px-4 py-3 uppercase text-slate-300">
                      {item?.category ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-right font-semibold text-emerald-300">
                      {stock.quantity_available}
                    </td>
                    <td className="px-4 py-3 text-right font-semibold text-amber-300">
                      {stock.quantity_reserved}
                    </td>
                    <td className="px-4 py-3 text-right font-semibold text-white">
                      {total}
                    </td>
                    <td className="px-4 py-3">
                      {isLow ? (
                        <StatusBadge value="warning" label="LOW STOCK" />
                      ) : (
                        <StatusBadge value="operational" label="SUFFICIENT" />
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
