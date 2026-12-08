"""Pydantic request / response models."""
from datetime import date, datetime
from typing import Any

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- catalogue
class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str | None = None


class CategoryOut(ORM, CategoryIn):
    id: int
    is_active: bool
    product_count: int = 0


class SupplierIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    contact_person: str | None = None
    phone: str | None = Field(default=None, max_length=30)
    email: str | None = Field(default=None, max_length=120)
    address: str | None = None
    lead_time_days: int = Field(default=5, ge=0, le=365)
    notes: str | None = None
    is_active: bool = True

    @field_validator("email")
    @classmethod
    def email_shape(cls, v):
        if v and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
            raise ValueError("email must look like name@domain.tld")
        return v

    @field_validator("phone")
    @classmethod
    def phone_chars(cls, v):
        if v and not all(c.isdigit() or c in "+- ()" for c in v):
            raise ValueError("phone may contain digits, spaces, +, -, ( ) only")
        return v


class SupplierOut(ORM, SupplierIn):
    id: int


class ProductIn(BaseModel):
    sku: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=120)
    description: str | None = None
    category_id: int
    supplier_id: int | None = None
    unit: str = "piece"
    pack_size: int = Field(default=1, ge=1)
    purchase_cost: float = Field(ge=0)
    selling_price: float = Field(ge=0)
    lead_time_days: int = Field(default=5, ge=0, le=365)
    safety_stock_override: float | None = Field(default=None, ge=0)
    reorder_point_override: float | None = Field(default=None, ge=0)
    is_active: bool = True


class ProductOut(ORM, ProductIn):
    id: int
    category_name: str | None = None
    supplier_name: str | None = None
    on_hand: float = 0
    incoming: float = 0
    margin_warning: bool = False
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------- sales
class SaleItemIn(BaseModel):
    product_id: int
    quantity: float = Field(gt=0)
    unit_price: float | None = Field(default=None, ge=0)   # defaults to the product's selling price
    discount: float = Field(default=0, ge=0)               # absolute amount per line


class SaleIn(BaseModel):
    sold_at: datetime | None = None
    customer_reference: str | None = None
    items: list[SaleItemIn] = Field(min_length=1)


class SaleItemOut(ORM):
    id: int
    product_id: int
    product_name: str | None = None
    sku: str | None = None
    quantity: float
    unit_price: float
    discount: float
    line_total: float


class SaleOut(ORM):
    id: int
    transaction_number: str
    sold_at: datetime
    customer_reference: str | None
    source: str
    total_amount: float
    items: list[SaleItemOut] = []


# ---------------------------------------------------------------- purchases
class POItemIn(BaseModel):
    product_id: int
    ordered_quantity: float = Field(gt=0)
    unit_cost: float | None = Field(default=None, ge=0)


class POIn(BaseModel):
    supplier_id: int
    expected_delivery_at: date | None = None
    items: list[POItemIn] = Field(min_length=1)


class POReceiveItem(BaseModel):
    product_id: int
    quantity: float = Field(gt=0)


class POReceiveIn(BaseModel):
    items: list[POReceiveItem] = Field(min_length=1)


class POItemOut(ORM):
    id: int
    product_id: int
    product_name: str | None = None
    sku: str | None = None
    ordered_quantity: float
    received_quantity: float
    unit_cost: float


class POOut(ORM):
    id: int
    purchase_number: str
    supplier_id: int
    supplier_name: str | None = None
    status: str
    ordered_at: datetime
    expected_delivery_at: date | None
    received_at: datetime | None
    items: list[POItemOut] = []


# ---------------------------------------------------------------- inventory
class AdjustmentIn(BaseModel):
    product_id: int
    quantity_change: float
    movement_type: str = "adjustment"      # adjustment | customer_return | supplier_return | write_off | opening_balance
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("quantity_change")
    @classmethod
    def nonzero(cls, v):
        if v == 0:
            raise ValueError("quantity_change cannot be zero")
        return v


class MovementOut(ORM):
    id: int
    product_id: int
    movement_type: str
    quantity_change: float
    reference_type: str | None
    reference_id: int | None
    reason: str | None
    created_by: str
    created_at: datetime


class StockRow(BaseModel):
    product_id: int
    sku: str
    name: str
    category: str
    unit: str
    on_hand: float
    incoming: float
    inventory_position: float
    purchase_cost: float
    stock_value: float
    avg_daily_demand: float
    days_of_cover: float | None
    status: str


class Recommendation(BaseModel):
    product_id: int
    sku: str
    name: str
    supplier: str | None
    status: str
    priority: int
    on_hand: float
    incoming: float
    inventory_position: float
    avg_daily_demand: float
    demand_std: float
    lead_time_days: int
    forecast_demand_lead_time: float
    safety_stock: float
    reorder_point: float
    eoq: float | None
    target_stock: float
    suggested_order_quantity: float
    order_value: float
    forecast_source: str
    explanation: dict[str, Any]


# ---------------------------------------------------------------- forecasting
class ForecastRequest(BaseModel):
    product_id: int
    horizon: int = Field(default=7)

    @field_validator("horizon")
    @classmethod
    def allowed(cls, v):
        if v not in (7, 15, 30):
            raise ValueError("horizon must be 7, 15 or 30")
        return v


class ForecastPoint(BaseModel):
    forecast_date: date
    predicted_units: float


class ForecastOut(BaseModel):
    product_id: int
    sku: str
    name: str
    horizon: int
    model_name: str
    model_version: str
    generated_at: datetime
    training_data_end_date: date | None
    history_days: int
    is_baseline_fallback: bool
    warning: str | None
    validation_metrics: dict[str, Any] | None
    total_predicted_units: float
    points: list[ForecastPoint]
    history: list[dict[str, Any]]


class SettingsOut(BaseModel):
    service_level: float
    ordering_cost: float
    holding_cost_rate: float
    review_period_days: int
    demand_window_days: int
    excess_cover_days: int


class SettingsIn(BaseModel):
    service_level: float | None = Field(default=None, gt=0.5, lt=0.9999)
    ordering_cost: float | None = Field(default=None, ge=0)
    holding_cost_rate: float | None = Field(default=None, gt=0, le=2)
    review_period_days: int | None = Field(default=None, ge=1, le=90)
    demand_window_days: int | None = Field(default=None, ge=7, le=365)
    excess_cover_days: int | None = Field(default=None, ge=7, le=365)
