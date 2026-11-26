import { Link } from "react-router";
import { Compass } from "lucide-react";
import { Card, Empty } from "@/components/ui/core";

export function KhongThay() {
  return (
    <Card>
      <Empty icon={<Compass className="size-8" />} title="Không có trang này">
        <Link to="/" className="text-accent hover:underline">
          Về Trung tâm điều hành
        </Link>
      </Empty>
    </Card>
  );
}
