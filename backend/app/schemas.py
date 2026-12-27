"""Pydantic schemas for Twiggy Genie REST API and shared payloads."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SignupRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    city: str = Field(default="Bengaluru")
    diet: str = Field(default="nonveg")
    allergens: list[str] = Field(default_factory=list)
    default_budget: float | None = Field(default=None, gt=0)
    preferred_cuisines: list[str] = Field(default_factory=list)
    address_line1: str = Field(default="Default Street, City Center")
    pincode: str = Field(default="")


class LoginRequest(BaseModel):
    email: str
    password: str


class EvalTokenRequest(BaseModel):
    diet: str = Field(default="nonveg")
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru")
    budget: float | None = Field(default=None, gt=0)


class EvalTokenResponse(BaseModel):
    token: str


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    city: str | None = None
    diet: str | None = None
    allergens: list[str] | None = None
    default_budget: float | None = Field(default=None, ge=0)
    preferred_cuisines: list[str] | None = None
    address_line1: str | None = None
    pincode: str | None = None
    lat: float | None = None
    lng: float | None = None


class AddressCreateRequest(BaseModel):
    label: str = Field(default="Home", max_length=64)
    line1: str = Field(..., min_length=1, max_length=255)
    city: str
    pincode: str = Field(default="", max_length=16)
    lat: float | None = None
    lng: float | None = None
    is_default: bool = True


class AddressUpdateRequest(BaseModel):
    label: str | None = Field(default=None, max_length=64)
    line1: str | None = Field(default=None, min_length=1, max_length=255)
    city: str | None = None
    pincode: str | None = Field(default=None, max_length=16)
    lat: float | None = None
    lng: float | None = None
    is_default: bool | None = None


class PreferencesUpdateRequest(BaseModel):
    preferred_spice_max: int | None = Field(default=None, ge=0, le=5)
    notify_order_updates: bool | None = None
    default_delivery_instructions: str | None = None
    theme: str | None = None


class CartItemAddRequest(BaseModel):
    dish_id: str
    quantity: int = Field(..., ge=0, le=100)


class CartItemUpdateRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=100)


class OrderPreviewRequest(BaseModel):
    delivery_instructions: str = Field(default="")
    budget_cap: float | None = Field(default=None, gt=0)
    conversation_id: str | None = None


class OrderPlaceRequest(BaseModel):
    confirmation_id: str
    confirm_high_value: bool = False
    confirm_budget_override: bool = False


class OrderCancelRequest(BaseModel):
    reason: str = Field(default="Cancelled by user")


class OrderFeedbackRequest(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    food_rating: int | None = Field(default=None, ge=1, le=5)
    delivery_rating: int | None = Field(default=None, ge=1, le=5)
    safety_accurate: bool = True
    tags: list[str] = Field(default_factory=list, max_length=10)
    comment: str = Field(default="", max_length=1000)


class ChatMessageRequest(BaseModel):
    conversation_id: str | None = None
    message: str = Field(..., min_length=1, max_length=2000)


class ApproveConfirmationRequest(BaseModel):
    confirmation_id: str
    approve_high_value: bool = False
    approve_budget_override: bool = False


class AuthUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    email: str
    is_eval_user: bool


class GenericMessage(BaseModel):
    message: str
    details: dict[str, Any] | None = None
    timestamp: datetime | None = None
